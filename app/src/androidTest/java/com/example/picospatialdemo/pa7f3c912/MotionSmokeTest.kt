package com.example.picospatialdemo.pa7f3c912

import android.content.Intent
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.util.Base64
import java.io.ByteArrayOutputStream
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.decodePicture
import org.json.JSONObject
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import java.nio.ByteBuffer
import java.nio.ByteOrder
import androidx.test.platform.app.InstrumentationRegistry
import com.example.picospatialdemo.pa7f3c912.platform.LaunchActivity
import com.example.picospatialdemo.pa7f3c912.platform.SpatialApplication
import com.example.picospatialdemo.pa7f3c912.ui.voice.Event
import com.example.picospatialdemo.pa7f3c912.ui.voice.Headwear
import com.example.picospatialdemo.pa7f3c912.ui.voice.Outfit
import com.example.picospatialdemo.pa7f3c912.ui.voice.PetMove
import org.junit.Assert.*
import org.junit.Test

class MotionSmokeTest {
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
        assertEquals(PetMove.entries.map { it.name }.toSet() + setOf("idle", "jawLevel"), durations.keys)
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
        val saved = vm.uiState.value.outfit
        try {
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
            send(Event.ChangeOutfit(saved))
            send(Event.StopMoves)
            send(Event.DisconnectClicked)
        }
    }
}
