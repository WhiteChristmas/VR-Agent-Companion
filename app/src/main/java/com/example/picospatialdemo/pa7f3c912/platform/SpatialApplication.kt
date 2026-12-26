package com.example.picospatialdemo.pa7f3c912.platform

import android.app.Application
import com.example.picospatialdemo.pa7f3c912.data.repository.AndroidPairingStore
import com.example.picospatialdemo.pa7f3c912.data.repository.BridgeVoiceRepository
import com.example.picospatialdemo.pa7f3c912.mainApp
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceViewModel
import com.example.picospatialdemo.pa7f3c912.ui.voice.CompanionRole
import com.example.picospatialdemo.pa7f3c912.ui.voice.Event
import com.example.picospatialdemo.pa7f3c912.ui.voice.Headwear
import com.example.picospatialdemo.pa7f3c912.ui.voice.IdleStyle
import com.example.picospatialdemo.pa7f3c912.ui.voice.Outfit
import com.pico.spatial.ui.foundation.dsl.launch

class SpatialApplication : Application() {
    // Restore once before either spatial window reads the first frame.
    val voiceViewModel: VoiceViewModel by lazy {
        val prefs = getSharedPreferences("voice", MODE_PRIVATE)
        val headwear = prefs.getString("headwear", null)

        VoiceViewModel(BridgeVoiceRepository(pairingStore = AndroidPairingStore(this))).apply {
            CompanionRole.entries.find { it.id == prefs.getString("role", null) }?.let { onEvent(Event.ChangeRole(it)) }
            onEvent(Event.ChangeOutfit(Outfit(
                Headwear.entries.find { it.name == headwear } ?: Headwear.NONE,
                prefs.getBoolean("studio", false),
            )))
            onEvent(Event.BreakReminders(prefs.getBoolean("breakReminders", false)))

            prefs.getString("address", null)?.let { onEvent(Event.ServerAddressChanged(it)) }
        }
    }

    override fun onCreate() {
        super.onCreate()
        launch(::mainApp)
    }
}
