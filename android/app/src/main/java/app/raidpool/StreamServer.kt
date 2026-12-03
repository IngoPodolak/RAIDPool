package app.raidpool

import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.UUID
import kotlin.concurrent.thread

/**
 * Kleiner Zwischenserver nur auf diesem Gerät (127.0.0.1): der eingebaute Player (VLC) holt Videos darüber vom Server –
 * die App fügt Geräteschlüssel bzw. HA-Sitzung hinzu, Spulen (Range) geht durch.
 */
object StreamServer {
    private var sock: ServerSocket? = null
    private val key = UUID.randomUUID().toString().replace("-", "")
    val port: Int get() = ensure().localPort

    private fun ensure(): ServerSocket {
        sock?.let { if (!it.isClosed) return it }
        val s = ServerSocket(0, 16, InetAddress.getByName("127.0.0.1"))
        sock = s
        thread(isDaemon = true, name = "rp-stream") { while (!s.isClosed) try { val c = s.accept(); thread(isDaemon = true) { serve(c) } } catch (e: Exception) { } }
        return s
    }

    fun url(apiPathAndQuery: String) = "http://127.0.0.1:$port/$key$apiPathAndQuery"

    private fun serve(c: Socket) {
        c.use { s ->
            try {
                val rd = BufferedReader(InputStreamReader(s.getInputStream(), Charsets.ISO_8859_1))
                val line = rd.readLine() ?: return
                val parts = line.split(" ")
                if (parts.size < 2) return
                val method = parts[0]
                var path = parts[1]
                var range: String? = null
                while (true) { val h = rd.readLine() ?: break; if (h.isEmpty()) break; if (h.startsWith("Range:", true)) range = h.substringAfter(':').trim() }
                val out = s.getOutputStream()
                if (!path.startsWith("/$key/")) { out.write("HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".toByteArray()); return }
                path = path.removePrefix("/$key")
                Server.call(if (method == "HEAD") "HEAD" else "GET", path, null, null, range).use { r ->
                    val sb = StringBuilder("HTTP/1.1 ${r.code} ${r.message.ifEmpty { "OK" }}\r\n")
                    for (n in listOf("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Last-Modified")) r.header(n)?.let { sb.append("$n: $it\r\n") }
                    sb.append("Connection: close\r\n\r\n")
                    out.write(sb.toString().toByteArray(Charsets.ISO_8859_1))
                    if (method != "HEAD") r.body?.byteStream()?.copyTo(out, 1 shl 16)
                    out.flush()
                }
            } catch (e: Exception) { }
        }
    }
}
