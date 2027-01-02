package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import android.content.res.AssetManager
import android.util.JsonReader
import com.example.picospatialdemo.pa7f3c912.ui.voice.WhaleInfo
import com.example.picospatialdemo.pa7f3c912.ui.voice.whaleVersion
import java.io.DataInputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder

// Consult the loaded GLB's asset.extras, never the filename or another model's delivery profile.
// Stop at asset and skip geometry arrays without building a second in-memory glTF document.
internal fun readWhaleInfo(assets: AssetManager, file: String): WhaleInfo? = runCatching {
    DataInputStream(assets.open(file)).use { stream ->
        val header = ByteBuffer.wrap(ByteArray(20).also { stream.readFully(it) }).order(ByteOrder.LITTLE_ENDIAN)
        require(header.int == 0x46546C67 && header.int == 2)
        val total = header.int
        val length = header.int
        require(header.int == 0x4E4F534A && length in 1..(16 * 1024 * 1024) && length + 20 <= total)
        // Bound the reader to the JSON chunk even when extras are missing.
        val json = ByteArray(length).also { stream.readFully(it) }
        JsonReader(json.inputStream().reader(Charsets.UTF_8)).use { reader ->
            if (!reader.enterField("asset") || !reader.enterField("extras")) return@runCatching null
            var version: String? = null
            var vrm: Boolean? = null
            reader.beginObject()
            while (reader.hasNext()) {
                when (reader.nextName()) {
                    "remaster" -> version = whaleVersion(reader.nextString())
                    "vrm" -> vrm = reader.nextBoolean()
                    else -> reader.skipValue()
                }
            }
            WhaleInfo(version, vrm)
        }
    }
}.getOrNull()

private fun JsonReader.enterField(name: String): Boolean {
    beginObject()
    while (hasNext()) {
        if (nextName() == name) return true
        skipValue()
    }
    return false
}
