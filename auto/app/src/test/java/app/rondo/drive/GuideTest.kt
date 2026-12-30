package app.rondo.drive

import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class GuideTest {
    // 3 km nach Osten, dann 1 km nach Norden
    private val a = P(10.0, 50.0); private val b = Geo.move(a, 90.0, 3000.0); private val c = Geo.move(b, 0.0, 1000.0)
    private val three = listOf(Lane(listOf(Dir.STRAIGHT), null), Lane(listOf(Dir.STRAIGHT, Dir.LEFT), Dir.LEFT), Lane(listOf(Dir.LEFT), Dir.LEFT))
    private fun route() = Route(listOf(a, b, c), 300.0, 90, listOf(Maneuver(0.0, 0.0, Kind.DEPART), Maneuver(3000.0, 200.0, Kind.LEFT, "Ringstraße"), Maneuver(4000.0, 300.0, Kind.ARRIVE)),
        listOf(Lanes(2600.0, 3000.0, three)), listOf(Limit(0.0, 2000.0, 70), Limit(2000.0, 4000.0, 50)), listOf(Jam(1500.0, 1900.0, 90, 2, "JAM")), listOf(Stretch(0.0, 4000.0, "NL")))
    private fun fix(p: P, brg: Double, v: Double = 50.0) = Fix(p, brg, v, 0)

    @Test fun fuehrt() {
        val g = Guide(route()); val n = g.update(fix(Geo.move(a, 90.0, 1000.0), 90.0))
        assertEquals(1000.0, n.m, 5.0); assertEquals(Kind.LEFT, n.next!!.kind); assertEquals(2000.0, n.dist, 10.0); assertEquals(70, n.limit); assertEquals("NL", n.land)
        assertEquals(500.0, n.jamIn, 10.0); assertEquals(233.0, n.seconds, 3.0); assertTrue(n.lanes.isEmpty())
        val k = Guide(route()).update(fix(Geo.move(a, 90.0, 2700.0), 90.0)); assertEquals(3, k.lanes.size); assertEquals(50, k.limit)
        assertTrue(Guide(route()).update(fix(c, 0.0, 10.0)).done)
    }
    @Test fun ansagenEinmal() {
        val g = Guide(route()); val out = ArrayList<String>()
        var m = 0.0; while (m <= 4000) { val n = g.update(fix(if (m < 3000) Geo.move(a, 90.0, m) else Geo.move(b, 0.0, m - 3000), if (m < 3000) 90.0 else 0.0)); g.say(n, false)?.let { out += it }; m += 14 }
        assertEquals(listOf("In 400 Metern links abbiegen, Ringstraße. Nutze die beiden rechten Spuren", "In 150 Metern links abbiegen, Ringstraße. Nutze die beiden rechten Spuren", "Jetzt links abbiegen, Ringstraße", "In 400 Metern ist das Ziel erreicht", "In 150 Metern ist das Ziel erreicht", "Du hast dein Ziel erreicht"), out)
    }
    @Test fun merktFalschenWeg() {
        val g = Guide(route()); g.update(fix(Geo.move(a, 90.0, 500.0), 90.0)); var n: Now? = null
        for (i in 1..5) n = g.update(fix(Geo.move(Geo.move(a, 90.0, 500.0), 180.0, 40.0 * i + 30), 180.0)); assertTrue(n!!.off)
    }
    @Test fun blitzerJeLand() {
        assertEquals(CamRules.Mode.OFF, CamRules.mode("DE", emptyMap())); assertEquals(CamRules.Mode.ON, CamRules.mode("DE", mapOf("DE" to true))); assertEquals(CamRules.Mode.ON, CamRules.mode("nl", emptyMap()))
        assertEquals(CamRules.Mode.OFF, CamRules.mode("CH", mapOf("CH" to true))); assertEquals(CamRules.Mode.ZONE, CamRules.mode("FR", mapOf("FR" to true))); assertEquals(CamRules.Mode.OFF, CamRules.mode("", emptyMap())); assertEquals(CamRules.Mode.OFF, CamRules.mode("PL", emptyMap()))
    }
    @Test fun blitzerNurAufDerStrecke() {
        val r = Roads(); val p = Geo.move(a, 90.0, 1000.0); val on = Cam(1, Geo.move(p, 90.0, 300.0), 70, null); val side = Cam(2, Geo.move(Geo.move(p, 90.0, 200.0), 0.0, 90.0), 30, null); val back = Cam(3, Geo.move(p, 270.0, 100.0), 30, null)
        r.put(p, listOf(on, side, back)); assertEquals(1L, r.ahead(p, 90.0, 50.0, route(), 1000.0)!!.first.id); assertEquals(1L, r.ahead(p, 90.0, 50.0, null, 0.0)!!.first.id)
    }
    @Test fun tomtomBisher() {
        val r = Routing.parseClassic("""{"routes":[{"summary":{"lengthInMeters":2000,"travelTimeInSeconds":120,"trafficDelayInSeconds":30},"legs":[{"points":[{"latitude":50.0,"longitude":10.0},{"latitude":50.0,"longitude":10.01},{"latitude":50.0,"longitude":10.02},{"latitude":50.01,"longitude":10.02}]}],
          "sections":[{"startPointIndex":1,"endPointIndex":2,"sectionType":"LANES","lanes":[{"directions":["STRAIGHT"]},{"directions":["STRAIGHT","SLIGHT_RIGHT"],"follow":"SLIGHT_RIGHT"}]},{"startPointIndex":0,"endPointIndex":2,"sectionType":"SPEED_LIMIT","maxSpeedLimitInKmh":120},{"startPointIndex":0,"endPointIndex":3,"sectionType":"COUNTRY","countryCode":"DEU"}],
          "guidance":{"instructions":[{"routeOffsetInMeters":0,"travelTimeInSeconds":0,"maneuver":"DEPART"},{"routeOffsetInMeters":1430,"travelTimeInSeconds":60,"maneuver":"MOTORWAY_EXIT_RIGHT","signpostText":"Waldau, Ostheim","exitNumber":"12","roadNumbers":["A5"]},{"routeOffsetInMeters":2540,"travelTimeInSeconds":120,"maneuver":"ARRIVE"}]}}]}""").single()
        assertEquals(Kind.EXIT_R, r.moves[1].kind); assertEquals("12", r.moves[1].exit); assertEquals(Dir.SLIGHT_R, r.lanes[0].list[1].follow); assertNull(r.lanes[0].list[0].follow); assertEquals(120, r.limits[0].kmh); assertEquals("DE", r.countries[0].code); assertEquals(r.length, r.moves[2].at, .1)
        assertEquals("die Ausfahrt 12 Richtung Waldau und Ostheim nehmen", Speech.act(r.moves[1], true))
    }
    @Test fun tomtomNeu() {
        val r = Routing.parseOrbis("""{"routes":[{"summary":{"lengthInMeters":2000,"travelDurationInSeconds":120,"trafficDelayDurationInSeconds":30},"path":{"type":"LineString","coordinates":[[10.0,50.0],[10.02,50.0],[10.02,50.01]]},
          "sections":{"traffic":[{"startPathIndex":0,"endPathIndex":1,"iconCategory":"jam","delayDurationInSeconds":200,"delayMagnitude":"moderate"}],"speedLimit":[{"startPathIndex":0,"endPathIndex":1,"speedRestrictions":[{"type":"maximum","inKilometersPerHour":100}]}]},
          "instructions":[{"maneuver":"depart","routeOffsetInMeters":0},{"maneuver":"switchMotorwayLeft","routeOffsetInMeters":1430,"signpost":{"exitNumber":{"text":"7"},"towardName":{"text":"Nordhafen"}},"nextRoadInformation":{"properties":["motorway"],"roadShields":[{"roadNumber":{"text":"A67"}}]}},{"maneuver":"arriveLeft","routeOffsetInMeters":2540}]}]}""").single()
        assertEquals(Kind.KEEP_L, r.moves[1].kind); assertEquals("Nordhafen", r.moves[1].toward); assertEquals(listOf("A67"), r.moves[1].refs); assertEquals(2, r.jams[0].level); assertEquals(100, r.limits[0].kmh); assertEquals(Kind.ARRIVE_L, r.moves[2].kind); assertTrue(r.moves[1].motorway)
    }
    @Test fun freierDienstMitSpuren() {
        val t = """{"code":"Ok","routes":[{"distance":2540,"duration":150,"geometry":{"coordinates":[[10.0,50.0],[10.02,50.0],[10.02,50.01]]},"legs":[{"steps":[
          {"distance":1430,"duration":80,"name":"Hauptstraße","maneuver":{"type":"depart"},"intersections":[{"location":[10.0,50.0]}]},
          {"distance":1110,"duration":70,"name":"Ringstraße","maneuver":{"type":"turn","modifier":"left","bearing_before":90,"bearing_after":0},"intersections":[{"location":[10.02,50.0],"lanes":[{"indications":["left"],"valid":true,"valid_indication":"left"},{"indications":["straight"],"valid":false}]}]},
          {"distance":0,"duration":0,"name":"Ringstraße","maneuver":{"type":"arrive","modifier":"right"},"intersections":[]}]}]}]}"""
        val r = Routing.parseOsrm(t).single(); assertEquals(listOf(Kind.DEPART, Kind.LEFT, Kind.ARRIVE_R), r.moves.map { it.kind }); assertEquals(-90.0, r.moves[1].angle, .1)
        assertEquals(Dir.LEFT, r.lanes.single().list[0].follow); assertNull(r.lanes.single().list[1].follow); assertEquals(". Nutze die linke Spur", Speech.lanes(r.lanes.single().list))
        assertEquals(1, Routing.take(r, r).size)
        val other = Route(listOf(P(10.0, 50.0), P(10.04, 50.0)), 100.0, 0, emptyList()); assertTrue(Routing.take(other, r).isEmpty())
    }
    @Test fun updateReihenfolge() { assertTrue(Updater.code("0.2.0") > Updater.code("0.1.9")); assertTrue(Updater.code("0.10.0") > Updater.code("0.9.9")) }
    @Test fun einheitenUndLinks() {
        assertEquals("1,2 km", Units.dist(1240.0, false)); assertEquals("350 m", Units.dist(362.0, false)); assertEquals("0,8 mi", Units.dist(1240.0, true)); assertEquals(75, Units.speed(120.7, true)); assertEquals(121, Roads.kmh("75 mph")); assertEquals(0, Roads.kmh("none"))
        assertEquals(P(8.5, 50.1), Places.link("geo:0,0?q=50.1,8.5(Treffpunkt)")!!.at); assertEquals("Treffpunkt", Places.link("geo:0,0?q=50.1,8.5(Treffpunkt)")!!.name)
        assertEquals(P(8.5, 50.1), Places.link("Schau: https://maps.google.com/?q=50.1,8.5")!!.at); assertNull(Places.link("Hallo 5.5"))
    }
}
