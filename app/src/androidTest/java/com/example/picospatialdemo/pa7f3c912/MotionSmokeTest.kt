package com.example.picospatialdemo.pa7f3c912

import android.content.Intent
import android.os.Bundle
import android.os.Debug
import android.os.PowerManager
import android.os.SystemClock
import android.util.Log
import android.view.Choreographer
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.util.Base64
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.decodePicture
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.WhaleMorphProbe
import org.json.JSONObject
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import androidx.test.platform.app.InstrumentationRegistry
import com.example.picospatialdemo.pa7f3c912.platform.LaunchActivity
import com.example.picospatialdemo.pa7f3c912.platform.SpatialApplication
import com.example.picospatialdemo.pa7f3c912.ui.voice.Event
import com.example.picospatialdemo.pa7f3c912.ui.voice.CompanionRole
import com.example.picospatialdemo.pa7f3c912.ui.voice.Headwear
import com.example.picospatialdemo.pa7f3c912.ui.voice.IdleStyle
import com.example.picospatialdemo.pa7f3c912.ui.voice.Outfit
import com.example.picospatialdemo.pa7f3c912.ui.voice.PetMove
import org.junit.Assert.*
import org.junit.Test

class MotionSmokeTest {
    private fun callbackPercentileNs(interactive: Boolean, intervals: List<Long>, percentile: Int = 95): Long? {
        if (!interactive || intervals.size < 60 || intervals.sum() < 10_000_000_000L) return null
        return intervals.sorted()[(intervals.size * percentile - 1) / 100]
    }

    @Test fun callbackTimingNeedsActiveDisplayAndEnoughSamples() {
        val full = (1L..200L).map { it * 1_000_000L }
        assertNull(callbackPercentileNs(false, full))
        assertNull(callbackPercentileNs(true, emptyList()))
        assertNull(callbackPercentileNs(true, List(59) { 200_000_000L }))
        assertNull(callbackPercentileNs(true, List(600) { 10_000_000L }))
        assertEquals(190_000_000L, callbackPercentileNs(true, full.reversed()))
        assertEquals(100_000_000L, callbackPercentileNs(true, full.reversed(), 50))
    }

    /** UI callback spacing is diagnostic only. It is not the XR compositor frame time. */
    private fun samplePreview(label: String, onTick: (Int) -> Unit = {}): JSONObject {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val power = requireNotNull(instrumentation.targetContext.getSystemService(PowerManager::class.java))
        val intervals = ArrayList<Long>()
        var last = 0L
        var interactive = power.isInteractive
        val callback = object : Choreographer.FrameCallback {
            override fun doFrame(frameTimeNanos: Long) {
                if (last != 0L && frameTimeNanos > last) intervals.add(frameTimeNanos - last)
                last = frameTimeNanos
                Choreographer.getInstance().postFrameCallback(this)
            }
        }
        instrumentation.runOnMainSync { Choreographer.getInstance().postFrameCallback(callback) }
        try {
            repeat(48) {
                Thread.sleep(250)
                if (!power.isInteractive) interactive = false
                onTick(it + 1)
            }
        } finally {
            instrumentation.runOnMainSync { Choreographer.getInstance().removeFrameCallback(callback) }
        }
        val p95 = callbackPercentileNs(interactive, intervals)
        val result = "interactive=$interactive intervals=${intervals.size} spanMs=${intervals.sum() / 1_000_000}"
        val millis = p95?.let { it / 1_000_000.0 } ?: "unavailable"
        val median = callbackPercentileNs(interactive, intervals, 50)?.let { it / 1_000_000.0 } ?: "unavailable"
        Log.i("PortraitPreview", "$label $result uiCallbackP95Ms=$millis uiCallbackP50Ms=$median")
        if (InstrumentationRegistry.getArguments().getString("requireFrames") == "yes") {
            assertNotNull("Preview timing unavailable: $result", p95)
        }
        return JSONObject()
            .put("intervals", intervals.size)
            .put("spanMs", intervals.sum() / 1_000_000)
            .put("uiCallbackP50Ms", median)
            .put("uiCallbackP95Ms", millis)
    }

    private fun whalePortraitSha(app: SpatialApplication, asset: String, expected: String): String {
        val version = DataInputStream(app.assets.open(asset)).use { stream ->
            val header = ByteArray(20).also { stream.readFully(it) }
            val length = ByteBuffer.wrap(header).order(ByteOrder.LITTLE_ENDIAN).getInt(12)
            require(length in 1..(16 * 1024 * 1024))
            val json = ByteArray(length).also { stream.readFully(it) }
            val model = JSONObject(String(json, Charsets.UTF_8))
            val extras = model.getJSONObject("asset").getJSONObject("extras")
            assertTrue(extras.getBoolean("vrm"))
            assertEquals("Whale portrait study $expected", extras.getString("remaster"))
            assertEquals(48, model.getJSONArray("animations").length())
            if (expected == "19") {
                assertFalse(extras.has("whaleDelivery") || extras.has("profile"))
                19
            } else {
                assertEquals("headset", extras.getString("profile"))
                extras.getInt("whaleDelivery")
            }
        }
        // whaleDelivery identifies the dual-profile format. remaster above
        // identifies the actual model, including fractional revisions.
        assertEquals("Unexpected whale delivery", if (expected == "19") 19 else 30, version)
        val digest = java.security.MessageDigest.getInstance("SHA-256")
        app.assets.open(asset).use { input ->
            val buffer = ByteArray(64 * 1024)
            while (true) {
                val n = input.read(buffer)
                if (n < 0) break
                digest.update(buffer, 0, n)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it.toInt() and 255) }
    }

    /** Run alone in a fresh debug process. All numbers describe the application, not the XR compositor. */
    @Test fun whaleCandidate() {
        org.junit.Assume.assumeTrue(InstrumentationRegistry.getArguments().getString("whaleCandidate") == "yes")
        val expected = InstrumentationRegistry.getArguments().getString("whaleVersion", "30")
        val versions = setOf("19", "30", "30.2", "30.3", "30.31", "30.4", "30.41", "30.5", "30.6", "31", "31.1", "31.2", "32", "33", "34", "35", "36", "37", "38", "39", "40", "41", "42", "43", "44", "45", "46", "47", "48", "49", "50", "51", "52", "53", "54", "55")
        require(expected in versions) { "Expected whaleVersion in $versions" }
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.applicationContext as SpatialApplication
        val asset = "whale-portrait.glb"
        org.junit.Assume.assumeTrue(asset in app.assets.list("").orEmpty())
        val vm = app.voiceViewModel
        val original = vm.uiState.value
        org.junit.Assume.assumeTrue(original.phase == ConnectionPhase.DISCONNECTED &&
            original.preview == null && original.canPreview)
        val power = requireNotNull(app.getSystemService(PowerManager::class.java))
        assertTrue("Wake the display before the candidate check", power.isInteractive)
        fun send(event: Event) = instrumentation.runOnMainSync { vm.onEvent(event) }

        // Epoch-independent observation times include up to one poll plus logcat latency.
        // A unique marker excludes earlier loads, previews and stale process IDs.
        val token = "WhaleProbe-${SystemClock.elapsedRealtimeNanos()}"
        fun awaitNew(marker: String, timeoutMs: Long, since: String = token): Long {
            val deadline = SystemClock.elapsedRealtime() + timeoutMs
            do {
                val log = ProcessBuilder("logcat", "-d", "-v", "raw", "--pid=${android.os.Process.myPid()}",
                    "-s", "PortraitPreview:I", "NaiwaRig:I").start()
                val recent = log.inputStream.bufferedReader().use { it.readText() }.substringAfterLast(since, "")
                assertEquals(0, log.waitFor())
                assertFalse("Model load or playback failed", "Using static fallback" in recent || "Load failed:" in recent)
                assertTrue("Display slept during playback", power.isInteractive)
                if (marker in recent) return SystemClock.elapsedRealtime()
                Thread.sleep(100)
            } while (SystemClock.elapsedRealtime() < deadline)
            throw AssertionError("No fresh playback log for $marker")
        }

        fun interrupt(move: PetMove): Long {
            val request = "$token-${move.name}"
            Log.i("PortraitPreview", request)
            val start = SystemClock.elapsedRealtime()
            send(Event.PlayMoves(listOf(move), loop = true))
            val seen = awaitNew("Playing ${move.name} (48 clips)", 2000, request)
            assertEquals(move, vm.uiState.value.preview?.move)
            return seen - start
        }
        try {
            send(Event.ChangeRole(CompanionRole.WHALE))
            send(Event.ChangeIdleStyle(IdleStyle.PLAYFUL))
            val before = Debug.getPss()
            Log.i("PortraitPreview", token)
            val start = SystemClock.elapsedRealtime()
            app.startActivity(Intent(app, LaunchActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            val loaded = awaitNew("Loaded $asset", 90_000)
            val first = awaitNew("Playing idle (48 clips)", 10_000)
            val ready = Debug.getPss()
            awaitNew("Playing sitSeiza (48 clips)", 10_000)
            var wave = 0L
            var listen = 0L
            var seated = 0L
            val report = samplePreview("whaleCandidate sitSeiza-wave-listen") { tick ->
                when (tick) {
                    11 -> seated = Debug.getPss()
                    12 -> wave = interrupt(PetMove.wave)
                    16 -> listen = interrupt(PetMove.listen)
                }
            }
            val after = Debug.getPss()
            assertEquals(ConnectionPhase.DISCONNECTED, vm.uiState.value.phase)
            assertEquals(PetMove.listen, vm.uiState.value.preview?.move)
            // Read the identity after sampling so the probe does not warm the asset cache.
            val sha = whalePortraitSha(app, asset, expected)
            Log.i("PortraitPreview", "whaleCandidate version=$expected loadObservedMs=${loaded - start} " +
                "idleObservedMs=${first - start} seatToWaveObservedMs=$wave waveToListenObservedMs=$listen " +
                "pssBeforeKiB=$before pssReadyKiB=$ready pssSeatedKiB=$seated pssAfterKiB=$after")
            // Return one measurement with the current test result. Avoid collecting
            // historic logcat output or pairing timing and memory from different runs.
            report.put("version", expected.toDouble())
                .put("portraitSha256", sha).put("trialId", token.substringAfter('-'))
                .put("loadObservedMs", loaded - start).put("idleObservedMs", first - start)
                .put("seatToWaveObservedMs", wave).put("waveToListenObservedMs", listen)
                .put("pssBeforeKiB", before).put("pssReadyKiB", ready)
                .put("pssSeatedKiB", seated).put("pssAfterKiB", after)
            instrumentation.addResults(Bundle().apply { putString("whaleMeasurement", report.toString()) })
        } finally {
            send(Event.StopMoves)
            send(Event.ChangeRole(original.role))
            send(Event.ChangeIdleStyle(original.idleStyle))
        }
    }

    /** SDK weight readback in a fresh offline process. The greeting includes an authored AA vowel. */
    @Test fun whaleMorphPlayback() {
        val args = InstrumentationRegistry.getArguments()
        org.junit.Assume.assumeTrue(args.getString("whaleMorphs") == "yes")
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.applicationContext as SpatialApplication
        val vm = app.voiceViewModel
        val original = vm.uiState.value
        val power = requireNotNull(app.getSystemService(PowerManager::class.java))
        assertTrue("Wake the headset before testing", power.isInteractive)
        assertTrue("Disconnect voice and stop previews first", original.phase == ConnectionPhase.DISCONNECTED &&
            original.preview == null && original.canPreview)
        val expected = args.getString("whaleVersion", "51")
        val asset = "whale-portrait.glb"
        assertTrue("Missing local whale portrait", asset in app.assets.list("").orEmpty())
        val report = JSONObject().put("version", expected).put("portraitSha256", whalePortraitSha(app, asset, expected))
        val sitting = listOf("KneeFold", "SeatedDrape", "ApronEase", "TailLift")
        val keys = sitting + listOf("GreetingFold", "EA_aa")
        val frames = LinkedBlockingQueue<Pair<String, Map<String, Float>>>()
        var samples = 0
        fun send(event: Event) = instrumentation.runOnMainSync { vm.onEvent(event) }
        fun released(weights: Map<String, Float>) = keys.all { weights.getValue(it) <= .04f } &&
            weights.getValue("shadowScaleX") in .99f..1.01f &&
            weights.getValue("shadowScaleZ") in .99f..1.01f &&
            weights.getValue("shadowZ") in -.02f..0.02f

        // Work on the test thread. Save only the matching frames, never microphone input or logcat.
        fun await(phase: String, clip: String, timeoutMs: Long, matches: (Map<String, Float>) -> Boolean) {
            val deadline = SystemClock.elapsedRealtime() + timeoutMs
            var last: Pair<String, Map<String, Float>>? = null
            while (SystemClock.elapsedRealtime() < deadline) {
                assertTrue("Display slept during $phase", power.isInteractive)
                assertEquals(ConnectionPhase.DISCONNECTED, vm.uiState.value.phase)
                val frame = frames.poll(100, TimeUnit.MILLISECONDS) ?: continue
                last = frame
                samples++
                val (name, weights) = frame
                if (name != clip) continue
                assertTrue("Missing or invalid controller values in $phase: $weights",
                    keys.all { (weights[it] ?: Float.NaN) in 0f..1f } &&
                        listOf("EA_happy_mouth", "shadowScaleX", "shadowScaleZ", "shadowZ").all {
                            weights[it]?.isFinite() == true
                        })
                if (matches(weights)) {
                    report.put(phase, JSONObject(weights).put("clip", name))
                    return
                }
            }
            throw AssertionError("No SDK readback for $phase ($clip). Last frame $last, samples $samples")
        }

        assertNull(WhaleMorphProbe.observer)
        try {
            WhaleMorphProbe.observer = { clip, weights -> frames.offer(clip to weights) }
            send(Event.ChangeRole(CompanionRole.WHALE))
            send(Event.ChangeIdleStyle(IdleStyle.PLAYFUL))
            app.startActivity(Intent(app, LaunchActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            await("standing", "idle", 90_000, ::released)
            // The apron opens before the hem settles. All four channels must then hold together.
            await("unfold", "sitSeiza", 6_000) {
                it.getValue("ApronEase") > .6f && it.getValue("SeatedDrape") < .05f
            }
            await("seated", "sitSeiza", 3_000) { weights ->
                sitting.all { weights.getValue(it) > .95f } && weights.getValue("GreetingFold") < .01f &&
                    weights.getValue("shadowScaleX") in 1.41f..1.45f &&
                    weights.getValue("shadowScaleZ") in 1.70f..1.74f &&
                    weights.getValue("shadowZ") in -.23f..-.20f
            }
            send(Event.PlayMoves(listOf(PetMove.wave), loop = true))
            await("rising", "sitSeiza", 1_500) { it.getValue("TailLift") in 0.05f..0.9f }
            await("wave", "wave", 2_000, ::released)
            send(Event.StopMoves)
            // The following PLAYFUL routine naturally selects tailGreeting without a debug gesture.
            await("rest", "idle", 2_000, ::released)
            await("greeting", "tailGreeting", 6_000) { weights ->
                weights.getValue("GreetingFold") > .9f && weights.getValue("EA_aa") > .7f &&
                    weights.getValue("EA_happy_mouth") > .5f &&
                    sitting.all { weights.getValue(it) < .01f }
            }
            await("letGo", "tailGreeting", 2_000) {
                it.getValue("GreetingFold") < .05f && it.getValue("EA_aa") > .15f
            }
            await("closed", "idle", 2_000, ::released)
            report.put("samples", samples)
            instrumentation.addResults(Bundle().apply { putString("whaleMorphMeasurement", report.toString()) })
        } finally {
            WhaleMorphProbe.observer = null
            send(Event.StopMoves)
            send(Event.ChangeRole(original.role))
            send(Event.ChangeIdleStyle(original.idleStyle))
        }
    }

    @Test fun offlineRoleHandoff() {
        org.junit.Assume.assumeTrue(InstrumentationRegistry.getArguments().getString("handoff") == "yes")
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.applicationContext as SpatialApplication
        assertTrue("Local animated portraits required", app.assets.list("").orEmpty().toSet()
            .containsAll(listOf("dragon-portrait.glb", "whale-portrait.glb")))
        assertTrue("Wake the display before switching roles", app.getSystemService(PowerManager::class.java)?.isInteractive == true)
        val vm = app.voiceViewModel
        val original = vm.uiState.value
        fun send(event: Event) = instrumentation.runOnMainSync { vm.onEvent(event) }
        fun tap(role: CompanionRole, move: PetMove) {
            send(Event.OfflineTap(role))
            val preview = vm.uiState.value.preview
            assertEquals(move, preview?.move)
            assertFalse(preview?.tapLine.isNullOrBlank())
        }
        fun switchTo(role: CompanionRole) {
            send(Event.ChangeRole(role))
            assertEquals(role, vm.uiState.value.role)
            assertNull(vm.uiState.value.preview)
            assertEquals("offline QA", vm.uiState.value.draftText)
        }
        try {
            send(Event.DraftTextChanged("offline QA"))
            switchTo(CompanionRole.DRAGON)
            app.startActivity(Intent(app, LaunchActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            awaitPlayback("Playing idle (34 clips)")
            tap(CompanionRole.DRAGON, PetMove.fly)
            awaitPlayback("Playing fly (34 clips)")
            send(Event.StopMoves)
            assertNull(vm.uiState.value.preview)
            tap(CompanionRole.DRAGON, PetMove.shy)
            send(Event.StopMoves)
            tap(CompanionRole.DRAGON, PetMove.think)
            switchTo(CompanionRole.WHALE)
            send(Event.OfflineTap(CompanionRole.DRAGON))
            assertNull(vm.uiState.value.preview)
            awaitPlayback("Playing idle (33 clips)")
            tap(CompanionRole.WHALE, PetMove.shake)
            awaitPlayback("Playing shake (33 clips)")
            switchTo(CompanionRole.NAIWA)
            // The bundled rig includes idle and jawLevel in addition to the moves.
            awaitPlayback("Playing idle (${PetMove.entries.size + 2} clips)")
        } finally {
            send(Event.StopMoves)
            send(Event.ChangeRole(original.role))
            send(Event.ChangeIdleStyle(original.idleStyle))
            send(Event.DraftTextChanged(original.draftText))
        }
    }

    private fun rigLog(): String {
        val log = ProcessBuilder("logcat", "-d", "--pid=${android.os.Process.myPid()}",
            "-s", "NaiwaRig:D").start()
        val result = log.inputStream.bufferedReader().use { it.readText() }
        assertEquals(0, log.waitFor())
        return result
    }

    private fun awaitPlayback(marker: String) {
        val deadline = android.os.SystemClock.elapsedRealtime() + 90000
        while (true) {
            val result = rigLog()
            if (marker in result) return
            assertTrue("Missing $marker", android.os.SystemClock.elapsedRealtime() < deadline)
            Thread.sleep(200)
        }
    }

    /** Offline scene for spatial screenshots. Role changes here bypass preference writes. */
    @Test fun portraitPreview() {
        val id = InstrumentationRegistry.getArguments().getString("portrait")
        val originalDragon = id == "originalDragon"
        org.junit.Assume.assumeTrue(id == "whale" || id == "dragon" || originalDragon)
        val role = CompanionRole.entries.single { it.id == if (originalDragon) "dragon" else id }
        val move = if (originalDragon || InstrumentationRegistry.getArguments().getString("move") == "fly") PetMove.fly else PetMove.wave
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.applicationContext as SpatialApplication
        assertTrue("Wake the display before checking playback", app.getSystemService(PowerManager::class.java)?.isInteractive == true)
        val vm = app.voiceViewModel
        val original = vm.uiState.value
        fun send(event: Event) = instrumentation.runOnMainSync { vm.onEvent(event) }
        try {
            send(Event.ChangeRole(role))
            app.startActivity(Intent(app, LaunchActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            // Wait for this process's actual model load, not just the selected role.
            if (originalDragon) {
                assertFalse("Build with -PoriginalDragon=true", "dragon-portrait.glb" in app.assets.list("").orEmpty())
            }
            send(Event.PlayMoves(listOf(move), loop = true))
            val marker = "Playing ${move.name} (" + when (id) {
                "originalDragon" -> 42
                "dragon" -> 34
                else -> 33
            } + " clips)"
            awaitPlayback(marker)
            Thread.sleep(1000)
            assertEquals(role, vm.uiState.value.role)
            assertEquals(move, vm.uiState.value.preview?.move)
            if (InstrumentationRegistry.getArguments().getString("fixture") == "yes") {
                send(Event.StopMoves)
                try {
                    send(Event.ServerAddressChanged("127.0.0.1:18765"))
                    send(Event.ConnectClicked)
                    var peak = 0f
                    var pauses = 0
                    var audible = false
                    repeat(240) {
                        Thread.sleep(25)
                        val level = vm.speechLevel()
                        peak = maxOf(peak, level)
                        if (level > .1f) audible = true
                        if (audible && level == 0f) {
                            audible = false
                            pauses++
                        }
                    }
                    assertTrue("No speech bursts, peak=$peak", peak > .1f && pauses >= 2)
                    assertEquals(0f, vm.speechLevel(), 0f)
                    val events = rigLog().substringAfterLast(marker)
                    assertTrue("Jaw layer did not start", "Jaw layer active" in events)
                    assertTrue("Jaw did not settle during a pause", "Jaw layer at rest" in events)
                    assertFalse("Layer fell back", "Using authored mouth motion" in events)
                    assertTrue("No listening pose after interrupt", "Playing listen (" in events)
                } finally {
                    send(Event.DisconnectClicked)
                    send(Event.ServerAddressChanged(original.serverAddress))
                }
                return
            }
            android.util.Log.i("PortraitPreview", "Capture $id")
            samplePreview("$id ${move.name}")
        } finally {
            send(Event.StopMoves)
            send(Event.ChangeRole(original.role))
            send(Event.ChangeIdleStyle(original.idleStyle))
        }
    }

    @Test fun pictureIsResizedAndEncodedLocally() {
        val bitmap = Bitmap.createBitmap(2048, 1024, Bitmap.Config.ARGB_8888)
        val buffer = ByteArrayOutputStream()
        bitmap.compress(Bitmap.CompressFormat.PNG, 100, buffer)
        val picture = decodePicture(ImageDecoder.createSource(ByteBuffer.wrap(buffer.toByteArray())))
        assertEquals(1024, picture.bitmap.width)
        assertEquals(512, picture.bitmap.height)
        assertTrue(picture.summary.contains("偏暗"))
        val bytes = Base64.decode(picture.jpeg, Base64.NO_WRAP)
        assertEquals(0xff, bytes[0].toInt() and 255)
        assertEquals(0xd8, bytes[1].toInt() and 255)
        assertEquals(0xd9, bytes.last().toInt() and 255)
    }

    @Test fun checkPackagedTimings() {
        val assets = InstrumentationRegistry.getInstrumentation().targetContext.assets
        for (id in 1..5) {
            assets.open("naiwa-animated-$id.glb").use { check(it.available() > 0) }
        }
        val model = assets.open("naiwa-animated.glb").use { it.readBytes() }
        val length = ByteBuffer.wrap(model).order(ByteOrder.LITTLE_ENDIAN).getInt(12)
        val gltf = JSONObject(String(model, 20, length, Charsets.UTF_8))
        val clips = gltf.getJSONArray("animations")
        val accessors = gltf.getJSONArray("accessors")
        val durations = (0 until clips.length()).associate { index ->
            val clip = clips.getJSONObject(index)
            val times = clip.getJSONArray("samplers").getJSONObject(0).getInt("input")
            clip.getString("name") to accessors.getJSONObject(times).getJSONArray("max").getDouble(0)
        }
        assertEquals(PetMove.entries.map { it.name }.toSet() + setOf("idle", "jawLevel", "blinkLevel", "gazeLevel"), durations.keys)
        for (move in PetMove.entries) {
            assertEquals(move.name, move.ms.toDouble(), durations.getValue(move.name) * 1000, .1)
        }
    }

    @Test fun playOffline() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.applicationContext as SpatialApplication
        val vm = app.voiceViewModel
        fun send(event: Event) = instrumentation.runOnMainSync { vm.onEvent(event) }
        app.startActivity(Intent(app, LaunchActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        Thread.sleep(5000)
        val saved = vm.uiState.value
        try {
            send(Event.ChangeRole(CompanionRole.NAIWA))
            send(Event.ChangeOutfit(Outfit(Headwear.CAP, true)))
            send(Event.PlayMoves(listOf(PetMove.wave, PetMove.clap, PetMove.hug)))
            Thread.sleep(2900)
            assertEquals(4f, vm.uiState.value.outfit.frame)
            send(Event.ChangeOutfit(Outfit(Headwear.PHONES, true)))
            Thread.sleep(2600)
            assertEquals(5f, vm.uiState.value.outfit.frame)
            assertEquals(PetMove.hug, vm.uiState.value.preview?.move)
            send(Event.StopMoves)
            assertNull(vm.uiState.value.preview)
            if (InstrumentationRegistry.getArguments().getString("allMoves") == "yes") {
                for (moves in PetMove.entries.chunked(PetMove.LIMIT)) {
                    send(Event.PlayMoves(moves))
                    runBlocking {
                        val start = System.nanoTime()
                        var elapsed = 0L
                        for (move in moves) {
                            withTimeout(5500) { vm.uiState.first { it.preview?.move == move } }
                            val actual = (System.nanoTime() - start) / 1_000_000L
                            android.util.Log.i("MotionTiming", "${move.name} offsetMs=${actual - elapsed}")
                            assertEquals(move, vm.uiState.value.preview?.move)
                            elapsed += move.ms
                        }
                        withTimeout(5500) { vm.uiState.first { it.preview == null } }
                    }
                }
            }
            // Optional host fixture, reachable via adb reverse only.
            if (InstrumentationRegistry.getArguments().getString("console") == "yes") {
                send(Event.ServerAddressChanged("127.0.0.1:18766"))
                send(Event.ConnectClicked)
                runBlocking {
                    withTimeout(12000) {
                        val state = vm.uiState.first { s -> s.toolActivities.any { it.cli && it.summary.startsWith("[1s]") } }
                        val id = state.toolActivities.last { it.cli }.callId
                        for ((mode, expected) in listOf("console" to "中文测试", "stdout" to "aggregated_output",
                            "stderr" to "fixture diagnostic")) {
                            send(Event.ReadConsole(id, mode))
                            vm.uiState.first { s -> s.console?.let { it.mode == mode && it.text.contains(expected) } == true }
                        }
                        send(Event.ReadConsole(id, "stderr", cancel = true))
                        vm.uiState.first { s -> s.toolActivities.any { it.callId == id && it.status == "cancelled" } }
                    }
                }
            }
            if (InstrumentationRegistry.getArguments().getString("fixture") == "yes") {
                send(Event.ServerAddressChanged("127.0.0.1:18765"))
                send(Event.ConnectClicked)
                var peak = 0f
                var quietAfterSpeech = false
                repeat(120) {
                    Thread.sleep(50)
                    val level = vm.speechLevel()
                    peak = maxOf(peak, level)
                    if (peak > .1f && level == 0f) quietAfterSpeech = true
                }
                assertTrue("Expected playback on emulator, peak=$peak", peak > 0.1f)
                assertTrue("Expected mouth to close between bursts", quietAfterSpeech)
            }
        } finally {
            send(Event.DisconnectClicked)
            send(Event.ServerAddressChanged(saved.serverAddress))
            send(Event.StopMoves)
            send(Event.ChangeOutfit(saved.outfit))
            send(Event.ChangeRole(saved.role))
            send(Event.ChangeIdleStyle(saved.idleStyle))
        }
    }
}
