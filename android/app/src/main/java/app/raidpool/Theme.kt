package app.raidpool

import android.content.Context
import android.content.res.Configuration
import android.os.Build
import org.json.JSONObject

/** Farben für die Oberfläche: Material You (aus dem Hintergrundbild, ab Android 12), sonst Standardblau. */
object Theme {
    fun dark(c: Context) = (c.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES

    private fun hex(c: Context, id: Int): String = String.format("#%06X", 0xFFFFFF and c.getColor(id))

    private fun mix(a: String, b: String, t: Double): String {
        val x = Integer.parseInt(a.removePrefix("#"), 16); val y = Integer.parseInt(b.removePrefix("#"), 16)
        fun ch(v: Int, sh: Int) = (v shr sh) and 0xFF
        fun m(sh: Int) = (ch(x, sh) + (ch(y, sh) - ch(x, sh)) * t).toInt().coerceIn(0, 255)
        return String.format("#%02X%02X%02X", m(16), m(8), m(0))
    }

    fun json(c: Context): JSONObject {
        val d = dark(c)
        val o = JSONObject().put("dark", d)
        if (Build.VERSION.SDK_INT >= 31) {
            val r = android.R.color::class.java
            fun col(n: String) = hex(c, r.getField(n).getInt(null))
            val m = JSONObject()
            if (d) {
                val n900 = col("system_neutral1_900"); val n800 = col("system_neutral1_800")
                m.put("bg", mix(n900, "#000000", 0.4)).put("s1", n900).put("s2", mix(n900, n800, 0.3)).put("s3", mix(n900, n800, 0.75)).put("s4", n800)
                    .put("fg", col("system_neutral1_100")).put("mu", col("system_neutral2_200")).put("line", col("system_neutral2_700"))
                    .put("acc", col("system_accent1_200")).put("onAcc", col("system_accent1_800"))
                    .put("accC", col("system_accent1_700")).put("onAccC", col("system_accent1_100"))
                    .put("sec", col("system_accent2_700")).put("onSec", col("system_accent2_100"))
            } else {
                val n10 = col("system_neutral1_10"); val n50 = col("system_neutral1_50"); val n100 = col("system_neutral1_100")
                m.put("bg", n10).put("s1", n50).put("s2", mix(n50, n100, 0.35)).put("s3", mix(n50, n100, 0.7)).put("s4", n100)
                    .put("fg", col("system_neutral1_900")).put("mu", col("system_neutral2_700")).put("line", col("system_neutral2_200"))
                    .put("acc", col("system_accent1_600")).put("onAcc", "#FFFFFF")
                    .put("accC", col("system_accent1_100")).put("onAccC", col("system_accent1_900"))
                    .put("sec", col("system_accent2_100")).put("onSec", col("system_accent2_900"))
            }
            o.put("m3", m).put("accent", m.getString("acc"))
        }
        return o
    }
}
