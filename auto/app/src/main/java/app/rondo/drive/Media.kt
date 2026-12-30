package app.rondo.drive

import android.app.PendingIntent
import android.app.SearchManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.net.Uri
import android.provider.MediaStore
import android.service.notification.NotificationListenerService
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata as Meta
import androidx.media3.common.Player
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.session.LibraryResult
import androidx.media3.session.MediaLibraryService
import androidx.media3.session.MediaSession
import com.google.common.collect.ImmutableList
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject
import org.xmlpull.v1.XmlPullParser
import java.io.File

/** Zugang zu dem, was gerade spielt. Android verlangt dafür die Freigabe „Benachrichtigungszugriff“; Benachrichtigungen selbst liest die App nicht. */
class Remote : NotificationListenerService() {
    companion object {
        const val YT = "com.google.android.apps.youtube.music"
        private fun me(c: Context) = ComponentName(c, Remote::class.java)
        fun allowed(c: Context) = android.provider.Settings.Secure.getString(c.contentResolver, "enabled_notification_listeners")?.contains(me(c).flattenToString()) == true
        fun ask(c: Context) = c.startActivity(Intent(android.provider.Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
        /** Der aktive Player, YouTube Music zuerst, eigene Podcasts ausgenommen. */
        fun player(c: Context): MediaController? = if (!allowed(c)) null else try { c.getSystemService(MediaSessionManager::class.java).getActiveSessions(me(c)).filter { it.packageName != c.packageName }.sortedWith(compareBy({ it.playbackState?.state != PlaybackState.STATE_PLAYING }, { it.packageName != YT })).firstOrNull() } catch (_: SecurityException) { null }
        fun title(m: MediaController) = m.metadata?.getString(MediaMetadata.METADATA_KEY_TITLE) ?: ""
        fun artist(m: MediaController) = m.metadata?.getString(MediaMetadata.METADATA_KEY_ARTIST) ?: ""
        fun art(m: MediaController) = m.metadata?.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART) ?: m.metadata?.getBitmap(MediaMetadata.METADATA_KEY_ART)
        fun playing(m: MediaController) = m.playbackState?.state == PlaybackState.STATE_PLAYING

        private fun open(c: Context, i: Intent) = try { c.startActivity(i.setPackage(YT).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); true } catch (_: Exception) { false }
        fun start(c: Context) = c.packageManager.getLaunchIntentForPackage(YT)?.let { c.startActivity(it); true } ?: false
        fun playlist(c: Context, id: String) = open(c, Intent(Intent.ACTION_VIEW, Uri.parse("https://music.youtube.com/watch?list=$id")))
        fun search(c: Context, q: String) = open(c, Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH).putExtra(MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/*").putExtra(SearchManager.QUERY, q))
    }
}

/** Gemerkte YouTube-Music-Playlists: in YouTube Music auf „Teilen“ und Rondo Drive wählen. */
object Lists {
    class Item(val id: String, val name: String)
    fun id(s: String) = Regex("(?:youtube\\.com|youtu\\.be)/\\S*[?&]list=([A-Za-z0-9_-]+)").find(s)?.groupValues?.get(1)
    fun all() = try { JSONArray(Store.get("yt", "[]")).objs().map { Item(it.optString("id"), it.optString("n")) } } catch (_: Exception) { emptyList() }
    fun put(l: List<Item>) = Store.set("yt", JSONArray(l.map { JSONObject().put("id", it.id).put("n", it.name) }).toString())
    fun name(id: String) = try { JSONObject(Net.text(Request.Builder().url("https://www.youtube.com/oembed".toHttpUrl().newBuilder().addQueryParameter("url", "https://www.youtube.com/playlist?list=$id").addQueryParameter("format", "json").build()).build())).optString("title") } catch (_: Exception) { "" }
}

data class Show(val url: String, val name: String, val by: String, val art: String)
data class Episode(val id: String, val title: String, val audio: String, val date: Long, val secs: Int, val show: Show)

/** Podcasts: Suche im offenen Verzeichnis von Apple, Folgen direkt aus dem RSS-Feed des Anbieters. */
object Pods {
    lateinit var dir: File
    fun init(c: Context) { dir = File(c.filesDir, "podcasts").apply { mkdirs() } }
    fun search(q: String) = JSONObject(Net.text(Request.Builder().url("https://itunes.apple.com/search".toHttpUrl().newBuilder().addQueryParameter("media", "podcast").addQueryParameter("country", "DE").addQueryParameter("limit", "15").addQueryParameter("term", q).build()).build())).optJSONArray("results").objs().filter { it.optString("feedUrl").isNotEmpty() }.map { Show(it.optString("feedUrl"), it.optString("collectionName"), it.optString("artistName"), it.optString("artworkUrl600")) }
    fun shows() = try { JSONArray(Store.get("pods", "[]")).objs().map { Show(it.optString("u"), it.optString("n"), it.optString("b"), it.optString("a")) } } catch (_: Exception) { emptyList() }
    fun setShows(l: List<Show>) = Store.set("pods", JSONArray(l.map { JSONObject().put("u", it.url).put("n", it.name).put("b", it.by).put("a", it.art) }).toString())
    fun has(s: Show) = shows().any { it.url == s.url }
    fun flip(s: Show) = setShows(if (has(s)) shows().filter { it.url != s.url } else shows() + s)

    private val feeds = HashMap<String, Pair<Long, List<Episode>>>()
    fun episodes(s: Show): List<Episode> { synchronized(feeds) { feeds[s.url]?.let { if (System.currentTimeMillis() - it.first < 1800000) return it.second } }
        val l = parse(Net.text(Request.Builder().url(s.url).build()), s); synchronized(feeds) { feeds[s.url] = System.currentTimeMillis() to l }; return l }
    fun known(id: String): Episode? = synchronized(feeds) { feeds.values.firstNotNullOfOrNull { x -> x.second.firstOrNull { it.id == id } } }
    /** Neueste Folge je Abo, die neuesten zuerst. */
    fun latest(): List<Episode> = shows().flatMap { s -> try { episodes(s).take(3) } catch (_: Exception) { emptyList() } }.sortedByDescending { it.date }
    fun parse(t: String, s: Show): List<Episode> {
        val x = android.util.Xml.newPullParser(); x.setFeature(XmlPullParser.FEATURE_PROCESS_NAMESPACES, false); x.setInput(t.reader()); val out = ArrayList<Episode>(); var on = false; var tag = ""; var title = ""; var audio = ""; var guid = ""; var date = 0L; var secs = 0
        while (x.next() != XmlPullParser.END_DOCUMENT) when (x.eventType) {
            XmlPullParser.START_TAG -> { tag = x.name; if (tag == "item") { on = true; title = ""; audio = ""; guid = ""; date = 0; secs = 0 } else if (on && tag == "enclosure" && audio.isEmpty() && (x.getAttributeValue(null, "type") ?: "audio").startsWith("audio")) audio = x.getAttributeValue(null, "url") ?: "" }
            XmlPullParser.TEXT -> if (on) { val v = x.text.trim(); if (v.isNotEmpty()) when (tag) { "title" -> title += v; "guid" -> guid += v; "pubDate" -> date = try { java.time.ZonedDateTime.parse(v, java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME).toInstant().toEpochMilli() } catch (_: Exception) { 0 }; "itunes:duration" -> secs = v.split(":").fold(0) { a, p -> a * 60 + (p.toDoubleOrNull()?.toInt() ?: 0) } } }
            XmlPullParser.END_TAG -> { if (x.name == "item") { on = false; if (audio.isNotEmpty()) out += Episode(guid.ifEmpty { audio }, title, audio, date, secs, s); if (out.size >= 60) return out }; tag = "" }
        }
        return out
    }
    fun file(e: Episode) = File(dir, "%08x.mp3".format(e.id.hashCode()))
    fun load(e: Episode) { val f = file(e); val t = File(f.path + ".tmp"); Net.http.newCall(Request.Builder().url(e.audio).build()).execute().use { r -> if (!r.isSuccessful) throw HttpFail(r.code, "Die Folge lässt sich nicht laden"); t.outputStream().use { o -> r.body!!.byteStream().copyTo(o) } }; t.renameTo(f) }
    fun pos(id: String) = Store.get("pos.$id", "0").toLongOrNull() ?: 0
    fun setPos(id: String, ms: Long) = Store.set("pos.$id", "$ms")
    fun item(e: Episode): MediaItem = MediaItem.Builder().setMediaId(e.id).setUri(if (file(e).exists()) Uri.fromFile(file(e)) else Uri.parse(e.audio))
        .setMediaMetadata(Meta.Builder().setTitle(e.title).setArtist(e.show.name).setArtworkUri(Uri.parse(e.show.art)).setIsPlayable(true).setIsBrowsable(false).setMediaType(Meta.MEDIA_TYPE_PODCAST_EPISODE).build()).build()
}

/** Podcast-Player. Er meldet sich auch bei Android Auto als eigene Quelle. */
class PodService : MediaLibraryService() {
    private var session: MediaLibrarySession? = null
    private fun folder(id: String, name: String, art: String = "") = MediaItem.Builder().setMediaId(id).setMediaMetadata(Meta.Builder().setTitle(name).setIsBrowsable(true).setIsPlayable(false).setMediaType(Meta.MEDIA_TYPE_FOLDER_PODCASTS).apply { if (art.isNotEmpty()) setArtworkUri(Uri.parse(art)) }.build()).build()
    private fun <T> later(f: () -> T): ListenableFuture<T> { val r = com.google.common.util.concurrent.SettableFuture.create<T>(); Thread { try { r.set(f()) } catch (e: Exception) { r.setException(e) } }.start(); return r }
    private val tree = object : MediaLibrarySession.Callback {
        override fun onGetLibraryRoot(s: MediaLibrarySession, b: MediaSession.ControllerInfo, p: LibraryParams?): ListenableFuture<LibraryResult<MediaItem>> = Futures.immediateFuture(LibraryResult.ofItem(folder("root", "Podcasts"), p))
        override fun onGetChildren(s: MediaLibrarySession, b: MediaSession.ControllerInfo, id: String, page: Int, size: Int, p: LibraryParams?): ListenableFuture<LibraryResult<ImmutableList<MediaItem>>> = later {
            val l = when { id == "root" -> listOf(folder("new", "Neue Folgen")) + Pods.shows().map { folder("show:" + it.url, it.name, it.art) }; id == "new" -> Pods.latest().take(30).map { Pods.item(it) }; else -> Pods.shows().firstOrNull { "show:" + it.url == id }?.let { x -> Pods.episodes(x).take(40).map { Pods.item(it) } } ?: emptyList() }
            LibraryResult.ofItemList(ImmutableList.copyOf(if (page > 0) emptyList() else l), p) }
        override fun onGetItem(s: MediaLibrarySession, b: MediaSession.ControllerInfo, id: String): ListenableFuture<LibraryResult<MediaItem>> = later { Pods.known(id)?.let { LibraryResult.ofItem(Pods.item(it), null) } ?: LibraryResult.ofError(LibraryResult.RESULT_ERROR_BAD_VALUE) }
        override fun onAddMediaItems(s: MediaSession, b: MediaSession.ControllerInfo, l: MutableList<MediaItem>): ListenableFuture<MutableList<MediaItem>> = later { l.mapNotNull { x -> (Pods.known(x.mediaId) ?: run { Pods.latest(); Pods.known(x.mediaId) })?.let { Pods.item(it) } ?: x.takeIf { it.localConfiguration != null } }.toMutableList() }
    }
    override fun onCreate() {
        super.onCreate()
        val p = ExoPlayer.Builder(this).setAudioAttributes(AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_SPEECH).build(), true).setHandleAudioBecomingNoisy(true).setSeekBackIncrementMs(30000).setSeekForwardIncrementMs(30000).build()
        p.addListener(object : Player.Listener { override fun onMediaItemTransition(i: MediaItem?, r: Int) { val id = i?.mediaId ?: return; val at = Pods.pos(id); if (at > 5000 && p.currentPosition < 1000) p.seekTo(at) }
            override fun onEvents(x: Player, e: Player.Events) { save(p) } })
        session = MediaLibrarySession.Builder(this, p, tree).setSessionActivity(PendingIntent.getActivity(this, 3, Intent(this, DriveActivity::class.java).putExtra("tab", 2), PendingIntent.FLAG_IMMUTABLE)).build()
        h.postDelayed(object : Runnable { override fun run() { if (p.isPlaying) save(p); h.postDelayed(this, 10000) } }, 10000)
    }
    private val h = android.os.Handler(android.os.Looper.getMainLooper())
    private fun save(p: Player) { val id = p.currentMediaItem?.mediaId ?: return; if (p.currentPosition > 3000) Pods.setPos(id, if (p.playbackState == Player.STATE_ENDED) 0 else p.currentPosition) }
    override fun onGetSession(c: MediaSession.ControllerInfo) = session
    override fun onDestroy() { h.removeCallbacksAndMessages(null); session?.run { player.release(); release() }; session = null; super.onDestroy() }
}
