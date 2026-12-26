package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.Event
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceUiState
import com.pico.spatial.ui.design.Button
import com.pico.spatial.ui.design.PicoTheme
import com.pico.spatial.ui.design.Text
import com.pico.spatial.ui.design.TextField

@Composable
fun ControlBar(state: VoiceUiState, onEvent: (Event) -> Unit) {
    val connected = state.phase == ConnectionPhase.CONNECTED
    val canSend = connected && state.draftText.isNotBlank()
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        TextField(
            value = state.draftText,
            onValueChange = { onEvent(Event.DraftTextChanged(it)) },
            modifier = Modifier.weight(1f),
            placeholder = { Text(if (connected) "给${state.characterName}发消息" else "可以先输入，连接后发送") },
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(onSend = { if (canSend) onEvent(Event.SendTextClicked) }),
        )
        if (state.draftSendFailed) {
            Text("未发出", color = PicoTheme.colorScheme.error, style = PicoTheme.typography.labelMedium)
        }
        Button(
            onClick = { onEvent(Event.SendTextClicked) },
            enabled = canSend,
            leadingIcon = { VoiceIcon(Glyph.Send) },
        ) { Text(if (state.draftSendFailed) "重试" else "发送") }
    }
}
