package com.example.picospatialdemo.pa7f3c912

import com.example.picospatialdemo.pa7f3c912.data.repository.AudioTurnGuard
import com.example.picospatialdemo.pa7f3c912.data.repository.BridgeVoiceRepository
import com.example.picospatialdemo.pa7f3c912.data.repository.InMemoryPairingStore
import com.example.picospatialdemo.pa7f3c912.data.repository.PairedCredential
import com.example.picospatialdemo.pa7f3c912.data.repository.PairingCrypto
import com.example.picospatialdemo.pa7f3c912.data.repository.VoiceAgentRepository
import com.example.picospatialdemo.pa7f3c912.data.repository.TaskRecovery
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.domain.model.SpeakerRole
import com.example.picospatialdemo.pa7f3c912.domain.model.VoiceBridgeEvent
import com.example.picospatialdemo.pa7f3c912.platform.VoiceAudioEngine
import com.example.picospatialdemo.pa7f3c912.ui.voice.Event
import com.example.picospatialdemo.pa7f3c912.ui.voice.CompanionRole
import com.example.picospatialdemo.pa7f3c912.ui.voice.AvatarAsset
import com.example.picospatialdemo.pa7f3c912.ui.voice.Headwear
import com.example.picospatialdemo.pa7f3c912.ui.voice.ModelPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.Outfit
import com.example.picospatialdemo.pa7f3c912.ui.voice.StageModel
import com.example.picospatialdemo.pa7f3c912.ui.voice.LIFE_SIZE_HEIGHT_M
import com.example.picospatialdemo.pa7f3c912.ui.voice.MAX_CHARACTER_HEIGHT_M
import com.example.picospatialdemo.pa7f3c912.ui.voice.MIN_CHARACTER_HEIGHT_M
import com.example.picospatialdemo.pa7f3c912.ui.voice.tapResponses
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.stateClip
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.resolveMascotSubtitle
import com.example.picospatialdemo.pa7f3c912.ui.voice.Feeling
import com.example.picospatialdemo.pa7f3c912.ui.voice.IdleStyle
import com.example.picospatialdemo.pa7f3c912.ui.voice.idleCycle
import com.example.picospatialdemo.pa7f3c912.ui.voice.reaction
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceViewModel
import com.example.picospatialdemo.pa7f3c912.domain.model.PetMood
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.Act
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.StageOffset
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.lightSummary
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.petAct
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.poseAt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import com.example.picospatialdemo.pa7f3c912.ui.voice.PetMove
import com.example.picospatialdemo.pa7f3c912.platform.SpeechEnvelope
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class VoiceViewModelTest {
    private val testDispatcher = StandardTestDispatcher()
    private lateinit var fakeRepo: FakeVoiceAgentRepository
    private lateinit var viewModel: VoiceViewModel

    @Before
    fun setUp() {
        Dispatchers.setMain(testDispatcher)
        fakeRepo = FakeVoiceAgentRepository()
        viewModel = VoiceViewModel(fakeRepo) { testDispatcher.scheduler.currentTime }
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun roleAndOutfitChangesDiscardOldStageDiagnostics() {
        val classic = StageModel(AvatarAsset.CLASSIC, false, ModelPhase.READY)
        val phone = Outfit(Headwear.PHONES)
        viewModel.reportModel(CompanionRole.NAIWA, Outfit(), classic)
        assertEquals(classic, viewModel.uiState.value.stageModel)
        viewModel.onEvent(Event.ChangeOutfit(phone))
        viewModel.reportModel(CompanionRole.NAIWA, Outfit(), classic)
        assertNull(viewModel.uiState.value.stageModel)
        val newModel = classic.copy(asset = AvatarAsset.PHONES)
        viewModel.reportModel(CompanionRole.NAIWA, phone, newModel)
        viewModel.onEvent(Event.ChangeOutfit(phone))
        assertEquals(newModel, viewModel.uiState.value.stageModel)
        viewModel.onEvent(Event.ChangeRole(CompanionRole.DRAGON))
        viewModel.reportModel(CompanionRole.NAIWA, phone, newModel)
        assertNull(viewModel.uiState.value.stageModel)
    }

    @Test
    fun awaitingApprovalDoesNotClaimExecution() = runTest {
        runCurrent()
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_codex_task", "running", "等待电脑确认，请在 Windows 客户端查看请求（60 秒）。", "a", true))
        runCurrent()
        assertTrue(viewModel.uiState.value.taskNotice.contains("等待电脑确认"))
        assertFalse(viewModel.uiState.value.taskNotice.contains("正在执行"))
    }

    @Test
    fun progressLinksToExactJobAndDoesNotExposeCommand() = runTest {
        runCurrent()
        val first = VoiceBridgeEvent.ToolUpdate("run_codex_task", "running", "[3s] Codex\n执行中 · git status", "a", true)
        fakeRepo.emit(first)
        fakeRepo.emit(first.copy(callId = "b", summary = "[4s] Codex\n执行中 · gradlew testDebugUnitTest private"))
        runCurrent()
        val state = viewModel.uiState.value
        assertEquals("Codex 正在跑测试 [4s]", state.taskNotice)
        assertEquals("b", state.noticeConsoleId)
        val selected = state.consoleTask("")!!.callId
        fakeRepo.emit(first.copy(callId = "b", status = "done"))
        runCurrent()
        assertEquals("b", viewModel.uiState.value.consoleTask(selected)?.callId)
        assertEquals("a", viewModel.uiState.value.consoleTask("")?.callId)
        viewModel.onEvent(Event.ClearFeedClicked)
        assertNull(viewModel.uiState.value.noticeConsoleId)
    }

    @Test
    fun onlyPrivateDiscoveredEndpointsAreOffered() {
        fun address(host: String, port: Int) =
            com.example.picospatialdemo.pa7f3c912.ui.voice.components.discoveredAddress(java.net.InetAddress.getByName(host), port)
        assertEquals("192.168.31.114:8765", address("192.168.31.114", 8765))
        assertNull(address("8.8.8.8", 8765))
        assertNull(address("127.0.0.1", 8765))
        assertNull(address("192.168.31.114", 0))
    }

    @Test
    fun consoleMatchesSelectedTaskAndModeAndRejectsStaleResponses() = runTest {
        runCurrent()
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_codex_task", "running", "working", "a", true))
        runCurrent()
        viewModel.onEvent(Event.ReadConsole("a", "stdout"))
        fakeRepo.emit(VoiceBridgeEvent.CliPage("a", "stdout", 5, "new"))
        fakeRepo.emit(VoiceBridgeEvent.CliPage("a", "stdout", 4, "stale"))
        fakeRepo.emit(VoiceBridgeEvent.CliPage("b", "stdout", 6, "other"))
        fakeRepo.emit(VoiceBridgeEvent.CliPage("a", "stderr", 7, "wrong stream"))
        runCurrent()
        assertEquals("new", viewModel.uiState.value.console?.text)
        viewModel.onEvent(Event.ReadConsole("a", "stdout"))
        assertEquals(5L, fakeRepo.version)
        viewModel.onEvent(Event.ClearFeedClicked)
        fakeRepo.emit(VoiceBridgeEvent.CliPage("a", "stdout", 8, "late"))
        runCurrent()
        assertNull(viewModel.uiState.value.console)
    }

    @Test
    fun connectWithoutMicPermissionAllowsTextAndLaterVoice() = runTest {
        viewModel.onEvent(Event.ConnectClicked)
        assertEquals(viewModel.uiState.value.serverAddress, fakeRepo.lastConnectedAddress)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        advanceUntilIdle()
        viewModel.onEvent(Event.DraftTextChanged("查看记忆"))
        viewModel.onEvent(Event.SendTextClicked)
        assertEquals("查看记忆", fakeRepo.sentText)
        viewModel.onEvent(Event.ToggleMuteClicked)
        assertEquals(true, fakeRepo.lastMuted)
        viewModel.onEvent(Event.MicPermissionUpdated(true))
        viewModel.onEvent(Event.ToggleMuteClicked)
        assertEquals(false, fakeRepo.lastMuted)
        assertEquals(1, fakeRepo.connections)
    }

    @Test
    fun connectWithMicPermissionDelegatesToRepositoryAndMergesTranscripts() = runTest {
        viewModel.onEvent(Event.MicPermissionUpdated(true))
        viewModel.onEvent(Event.ServerAddressChanged("192.168.31.114:8765"))
        viewModel.onEvent(Event.ConnectClicked)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "gemini-4-live ready"))
        fakeRepo.emit(VoiceBridgeEvent.Transcript(SpeakerRole.AGENT, "Hello"))
        fakeRepo.emit(VoiceBridgeEvent.Transcript(SpeakerRole.AGENT, ", connected to PC."))
        advanceUntilIdle()

        assertEquals("192.168.31.114:8765", fakeRepo.lastConnectedAddress)
        assertEquals(ConnectionPhase.CONNECTED, viewModel.uiState.value.phase)
        assertEquals(1, viewModel.uiState.value.transcripts.size)
        assertEquals("Hello, connected to PC.", viewModel.uiState.value.transcripts.first().text)
    }

    @Test
    fun toggleMuteUpdatesRepositoryState() = runTest {
        viewModel.onEvent(Event.ToggleMuteClicked)
        advanceUntilIdle()

        assertTrue(viewModel.uiState.value.isMuted)
        assertEquals(true, fakeRepo.lastMuted)
    }

    @Test
    fun normalizeWebSocketUrlPrependsSchemeWhenMissing() {
        assertEquals("wss://192.168.31.114:8765", BridgeVoiceRepository.normalizeWebSocketUrl("192.168.31.114:8765"))
        assertEquals("ws://127.0.0.1:8765", BridgeVoiceRepository.normalizeWebSocketUrl("127.0.0.1:8765"))
        assertEquals("ws://localhost:8765", BridgeVoiceRepository.normalizeWebSocketUrl("localhost:8765"))
        assertEquals("wss://example.com:8443", BridgeVoiceRepository.normalizeWebSocketUrl("wss://example.com:8443"))
        assertNull(BridgeVoiceRepository.normalizeWebSocketUrl("ws://192.168.31.114:8765"))
        assertNull(BridgeVoiceRepository.normalizeWebSocketUrl("ws://localhost.example:8765"))
        assertNull(BridgeVoiceRepository.normalizeWebSocketUrl("ws://[2001:db8::1]:8765"))
        assertEquals("ws://[::1]:8765", BridgeVoiceRepository.normalizeWebSocketUrl("ws://[::1]:8765"))
        assertNull(BridgeVoiceRepository.normalizeWebSocketUrl("   "))
    }

    @Test
    fun invalidSettingsCannotBecomeBridgeAddresses() {
        for (address in listOf("host:99999", "ws://", "host:", "not a host", "https://example.com")) {
            assertNull(address, BridgeVoiceRepository.normalizeWebSocketUrl(address))
        }
    }

    @Test
    fun companionsKeepOutfitAndHaveAnimatedAssets() {
        val roles = com.example.picospatialdemo.pa7f3c912.ui.voice.CompanionRole.entries
        assertEquals("奶蛙", viewModel.uiState.value.characterName)
        for (role in roles.drop(1)) {
            viewModel.onEvent(Event.ChangeRole(role))
            assertEquals(role.title, viewModel.uiState.value.characterName)
            val bytes = java.io.File("src/main/assets/${role.id}.glb").readBytes()
            val length = java.nio.ByteBuffer.wrap(bytes).order(java.nio.ByteOrder.LITTLE_ENDIAN).getInt(12)
            val header = String(bytes, 20, length)
            for (clip in listOf("idle", "wave", "talk", "jawLevel", "blinkLevel", "gazeLevel")) assertTrue(header.contains("\"name\":\"$clip\""))
        }
    }

    @Test
    fun draftSurvivesOfflineSendUntilUserSendsWhileConnected() = runTest {
        viewModel.onEvent(Event.DraftTextChanged("  介绍项目  "))
        viewModel.onEvent(Event.SendTextClicked)
        assertEquals("  介绍项目  ", viewModel.uiState.value.draftText)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "connected"))
        advanceUntilIdle()
        assertNull(fakeRepo.sentText)
        viewModel.onEvent(Event.SendTextClicked)
        assertEquals("介绍项目", fakeRepo.sentText)
        assertEquals("", viewModel.uiState.value.draftText)
    }

    @Test
    fun rejectedDraftSurvivesReconnectUntilManualRetry() = runTest {
        runCurrent()
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        runCurrent()
        fakeRepo.acceptText = false
        viewModel.onEvent(Event.DraftTextChanged("  检查项目  "))
        viewModel.onEvent(Event.SendTextClicked)
        assertEquals("  检查项目  ", viewModel.uiState.value.draftText)
        assertTrue(viewModel.uiState.value.draftSendFailed)
        fakeRepo.acceptText = true
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "lost"))
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        runCurrent()
        assertNull(fakeRepo.sentText)
        assertTrue(viewModel.uiState.value.draftSendFailed)
        viewModel.onEvent(Event.SendTextClicked)
        assertEquals("检查项目", fakeRepo.sentText)
        assertEquals("", viewModel.uiState.value.draftText)
        assertFalse(viewModel.uiState.value.draftSendFailed)
    }

    @Test
    fun editingRejectedDraftClearsFailureWithoutSending() = runTest {
        runCurrent()
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        runCurrent()
        fakeRepo.acceptText = false
        viewModel.onEvent(Event.DraftTextChanged("原文"))
        viewModel.onEvent(Event.SendTextClicked)
        assertTrue(viewModel.uiState.value.draftSendFailed)
        viewModel.onEvent(Event.DraftTextChanged("改写"))
        assertFalse(viewModel.uiState.value.draftSendFailed)
        assertEquals("改写", viewModel.uiState.value.draftText)
        assertNull(fakeRepo.sentText)
    }

    @Test
    fun establishedSessionRetriesLongerAndStopsAfterSevenAttempts() = runTest {
        runCurrent()
        viewModel.onEvent(Event.ConnectClicked)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        runCurrent()
        for ((index, seconds) in listOf(1, 3, 6, 10, 15, 20, 30).withIndex()) {
            fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "offline"))
            runCurrent()
            assertEquals(seconds, viewModel.uiState.value.retrySeconds)
            advanceTimeBy(seconds * 1000L)
            assertEquals(1, viewModel.uiState.value.retrySeconds)
            assertEquals(index + 1, fakeRepo.connections)
            runCurrent()
            assertEquals(0, viewModel.uiState.value.retrySeconds)
            assertEquals(index + 2, fakeRepo.connections)
        }
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "offline"))
        advanceUntilIdle()
        assertEquals(8, fakeRepo.connections)
        assertEquals(ConnectionPhase.ERROR, viewModel.uiState.value.phase)
        assertTrue(viewModel.uiState.value.isMuted)
        assertNull(fakeRepo.sentText)
    }

    @Test
    fun recoveryCancelsCountdownAndResetsNextDelay() = runTest {
        runCurrent()
        viewModel.onEvent(Event.ConnectClicked)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        repeat(3) {
            fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "lost"))
            advanceUntilIdle()
        }
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.DISCONNECTED, "lost"))
        advanceTimeBy(2500)
        assertEquals(8, viewModel.uiState.value.retrySeconds)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        advanceUntilIdle()
        assertEquals(0, viewModel.uiState.value.retrySeconds)
        assertEquals(4, fakeRepo.connections)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "lost"))
        runCurrent()
        assertEquals(1, viewModel.uiState.value.retrySeconds)
        viewModel.onEvent(Event.DisconnectClicked)
        advanceUntilIdle()
        assertEquals(4, fakeRepo.connections)
    }

    @Test
    fun pcRetryStopsAfterThreeAttempts() = runTest {
        viewModel.onEvent(Event.MicPermissionUpdated(true))
        viewModel.onEvent(Event.ConnectClicked)
        repeat(4) {
            fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "offline"))
            advanceUntilIdle()
        }
        assertEquals(4, fakeRepo.connections)
        assertEquals(ConnectionPhase.ERROR, viewModel.uiState.value.phase)
    }

    @Test
    fun disconnectCancelsQueuedRetry() = runTest {
        viewModel.onEvent(Event.MicPermissionUpdated(true))
        viewModel.onEvent(Event.ConnectClicked)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "offline"))
        testDispatcher.scheduler.runCurrent()
        assertEquals(ConnectionPhase.CONNECTING, viewModel.uiState.value.phase)
        viewModel.onEvent(Event.DisconnectClicked)
        advanceUntilIdle()
        assertEquals(1, fakeRepo.connections)
    }

    @Test
    fun voiceOutageKeepsTasksAndDraft() = runTest {
        viewModel.onEvent(Event.DraftTextChanged("继续"))
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_codex_task", "running", "working", "v"))
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.VOICE_ERROR, "offline"))
        advanceUntilIdle()
        assertTrue(viewModel.uiState.value.pcConnected)
        assertEquals("running", viewModel.uiState.value.toolActivities.single().status)
        viewModel.onEvent(Event.SendTextClicked)
        assertEquals("继续", viewModel.uiState.value.draftText)
        viewModel.onEvent(Event.RetryVoiceClicked)
        assertEquals(1, fakeRepo.retries)
        assertNull(fakeRepo.lastConnectedAddress)
    }

    @Test
    fun historyLimitKeepsRunningCodexTaskAndItsConsole() = runTest {
        runCurrent()
        val active = VoiceBridgeEvent.ToolUpdate("run_codex_task", "running", "处理中", "active", true)
        fakeRepo.emit(active)
        repeat(35) {
            fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("local_time", "done", "时间", "time-$it"))
            runCurrent()
        }
        val state = viewModel.uiState.value
        assertEquals(30, state.toolActivities.size)
        assertEquals("active", state.consoleTask("")?.callId)
        assertTrue(state.consoleTask("")?.cli == true)
        val id = state.consoleTask("")?.id
        fakeRepo.emit(active.copy(status = "done", summary = "完成"))
        runCurrent()
        assertEquals(id, viewModel.uiState.value.consoleTask("")?.id)
        assertEquals("done", viewModel.uiState.value.consoleTask("")?.status)
    }

    @Test
    fun interruptedTasksDoNotStayMarkedRunning() = runTest {
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_codex_task", "running", "starting", "a"))
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("read_workspace_file", "done", "complete", "b"))
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "offline"))
        advanceUntilIdle()
        assertEquals(listOf("unknown", "done"), viewModel.uiState.value.toolActivities.map { it.status })
    }

    @Test
    fun toolUpdatesWithMatchingCallIdUpdateCardInPlace() = runTest {
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_dev_command", "running", "[0s] ./gradlew", callId = "c1"))
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_dev_command", "running", "[2s] compiling...", callId = "c1"))
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_dev_command", "done", "[5s] exit=0", callId = "c1"))
        advanceUntilIdle()

        val tools = viewModel.uiState.value.toolActivities
        assertEquals(1, tools.size)
        assertEquals("done", tools.first().status)
        assertEquals("[5s] exit=0", tools.first().summary)
    }

    @Test
    fun startListeningConnectsUnmutedAndTogglesMuteWhenConnected() = runTest {
        viewModel.onEvent(Event.MicPermissionUpdated(true))
        viewModel.onEvent(Event.ToggleMuteClicked)
        assertTrue(viewModel.uiState.value.isMuted)

        viewModel.onEvent(Event.StartListeningClicked)
        assertEquals(1, fakeRepo.connections)
        assertFalse(viewModel.uiState.value.isMuted)
        assertEquals(false, fakeRepo.lastMuted)

        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        advanceUntilIdle()
        viewModel.onEvent(Event.StartListeningClicked)
        assertTrue(viewModel.uiState.value.isMuted)
        assertEquals(true, fakeRepo.lastMuted)
    }

    @Test
    fun liveSubtitleFollowsLatestAgentSpeechAndClearsOnUserTurnOrClear() = runTest {
        fakeRepo.emit(VoiceBridgeEvent.Transcript(SpeakerRole.AGENT, "你好"))
        fakeRepo.emit(VoiceBridgeEvent.Transcript(SpeakerRole.AGENT, "，我是奶蛙"))
        advanceUntilIdle()
        assertEquals("你好，我是奶蛙", viewModel.uiState.value.liveSubtitle)

        fakeRepo.emit(VoiceBridgeEvent.Transcript(SpeakerRole.USER, "看看代码"))
        advanceUntilIdle()
        assertEquals("", viewModel.uiState.value.liveSubtitle)

        fakeRepo.emit(VoiceBridgeEvent.Transcript(SpeakerRole.AGENT, "好的"))
        advanceUntilIdle()
        assertEquals("好的", viewModel.uiState.value.liveSubtitle)

        viewModel.onEvent(Event.ClearFeedClicked)
        assertEquals("", viewModel.uiState.value.liveSubtitle)
    }

    @Test
    fun changeCharacterHeightUpdatesAndClampsToValidRange() = runTest {
        viewModel.onEvent(Event.ChangeCharacterHeight(LIFE_SIZE_HEIGHT_M))
        assertEquals(LIFE_SIZE_HEIGHT_M, viewModel.uiState.value.characterHeightM, 1e-4f)
        viewModel.onEvent(Event.ChangeCharacterHeight(9.99f))
        assertEquals(MAX_CHARACTER_HEIGHT_M, viewModel.uiState.value.characterHeightM, 1e-4f)
        viewModel.onEvent(Event.ChangeCharacterHeight(0.01f))
        assertEquals(MIN_CHARACTER_HEIGHT_M, viewModel.uiState.value.characterHeightM, 1e-4f)
    }

    @Test
    fun panelVisibilityEventTracksPanelOpenState() = runTest {
        assertFalse(viewModel.uiState.value.isPanelOpen)
        viewModel.onEvent(Event.PanelVisibilityChanged(true))
        assertTrue(viewModel.uiState.value.isPanelOpen)
        viewModel.onEvent(Event.PanelVisibilityChanged(false))
        assertFalse(viewModel.uiState.value.isPanelOpen)
    }

    @Test
    fun imageSendRequiresCurrentDestinationAndDoesNotClearDraft() = runTest {
        runCurrent()
        val host = viewModel.uiState.value.serverAddress
        viewModel.onEvent(Event.DraftTextChanged("保留"))
        assertFalse(viewModel.sendImage("问题", "jpeg", "vision", host))
        fakeRepo.emit(VoiceBridgeEvent.AgentReady(false, "vision"))
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "OK"))
        runCurrent()
        assertFalse(viewModel.sendImage("问题", "jpeg", "changed", host))
        assertFalse(viewModel.sendImage("问题", "jpeg", "vision", "other"))
        assertFalse(viewModel.sendImage("问题", "a".repeat(1400001), "vision", host))
        assertEquals(0, fakeRepo.images)
        assertTrue(viewModel.sendImage("问题", "jpeg", "vision", host))
        assertEquals("保留", viewModel.uiState.value.draftText)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "offline"))
        runCurrent()
        assertFalse(viewModel.sendImage("问题", "jpeg", "vision", host))
        assertEquals(1, fakeRepo.images)
    }

    @Test
    fun visualSummaryTracksLightPosition() {
        assertTrue(lightSummary(intArrayOf(0,0,-1), 3).contains("右侧"))
        assertTrue(lightSummary(intArrayOf(0,-1,0), 3).contains("中间"))
        assertTrue(lightSummary(intArrayOf(-1,0,0), 3).contains("左侧"))
        assertTrue(lightSummary(IntArray(12), 3).contains("偏暗"))
        assertTrue(lightSummary(IntArray(12) { -1 }, 3).contains("明亮"))
    }

    @Test
    fun roleChangeEndsOldGestureAndFeelingButKeepsTheDraft() = runTest {
        runCurrent()
        fakeRepo.emit(VoiceBridgeEvent.Transcript(SpeakerRole.USER, "奶蛙，你真可爱！"))
        runCurrent()
        viewModel.onEvent(Event.DraftTextChanged("还没发送"))
        viewModel.onEvent(Event.PlayMoves(listOf(PetMove.wave, PetMove.hug), loop = true))
        runCurrent()
        assertEquals(Feeling.BASHFUL, viewModel.uiState.value.feeling)
        assertEquals(PetMove.wave, viewModel.uiState.value.preview?.move)
        viewModel.onEvent(Event.ChangeRole(CompanionRole.DRAGON))
        advanceTimeBy(6000)
        assertNull(viewModel.uiState.value.preview)
        assertEquals(Feeling.CALM, viewModel.uiState.value.feeling)
        assertEquals("还没发送", viewModel.uiState.value.draftText)
    }

    @Test
    fun offlineCaptionFollowsItsMoveAndCannotCoverANewReaction() = runTest {
        viewModel.onEvent(Event.ChangeRole(CompanionRole.DRAGON))
        for ((line, move) in CompanionRole.DRAGON.tapResponses()) {
            viewModel.onEvent(Event.OfflineTap(CompanionRole.DRAGON))
            runCurrent()
            assertEquals(move, viewModel.uiState.value.preview?.move)
            assertEquals(line, resolveMascotSubtitle(viewModel.uiState.value, false))
            advanceTimeBy(move.ms)
            runCurrent()
            assertNull(viewModel.uiState.value.preview)
            assertEquals("", resolveMascotSubtitle(viewModel.uiState.value, false))
        }
        viewModel.onEvent(Event.OfflineTap(CompanionRole.DRAGON))
        runCurrent()
        viewModel.onEvent(Event.PlayMoves(listOf(PetMove.hug)))
        runCurrent()
        assertTrue(resolveMascotSubtitle(viewModel.uiState.value, false).contains(PetMove.hug.label))
        viewModel.onEvent(Event.StopMoves)
        assertEquals("", resolveMascotSubtitle(viewModel.uiState.value, false))
    }

    @Test
    fun staleOrOnlineTapCannotReplaceCurrentRoleOrSpeech() = runTest {
        viewModel.onEvent(Event.ChangeRole(CompanionRole.WHALE))
        viewModel.onEvent(Event.OfflineTap(CompanionRole.DRAGON))
        runCurrent()
        assertNull(viewModel.uiState.value.preview)
        viewModel.onEvent(Event.OfflineTap(CompanionRole.WHALE))
        runCurrent()
        assertEquals(PetMove.shake, viewModel.uiState.value.preview?.move)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "connected"))
        runCurrent()
        assertNull(viewModel.uiState.value.preview)
        viewModel.onEvent(Event.OfflineTap(CompanionRole.WHALE))
        runCurrent()
        assertNull(viewModel.uiState.value.preview)
    }

    @Test
    fun localTapsUseDistinctRolesAndPartialRigsKeepTheirIdleClip() {
        assertTrue(CompanionRole.NAIWA.tapResponses().isEmpty())
        assertEquals(PetMove.shake, CompanionRole.WHALE.tapResponses().first().second)
        assertEquals(listOf(PetMove.fly, PetMove.shy, PetMove.think),
            CompanionRole.DRAGON.tapResponses().map { it.second })
        assertEquals("idle", stateClip(Act.WORK, setOf("idle", "talk")))
        assertEquals("work", stateClip(Act.WORK, setOf("idle", "work")))
    }

    @Test
    fun motionUsesLoadedClipsAndIgnoresPreviousRoles() = runTest {
        val dragon = com.example.picospatialdemo.pa7f3c912.ui.voice.CompanionRole.DRAGON
        viewModel.onEvent(Event.ChangeRole(dragon))
        viewModel.reportMotion("dragon", emptySet())
        viewModel.reportMotion("whale", setOf("dance"))
        assertTrue(fakeRepo.clips.isEmpty())
        val loaded = com.example.picospatialdemo.pa7f3c912.ui.voice.components.availableGestures(
            setOf("idle", "nod", "wave", "jawLevel", "blinkLevel", "gazeLevel", "decor"),
        )
        viewModel.reportMotion("dragon", loaded)
        assertEquals(setOf("nod", "wave"), fakeRepo.clips)
        assertTrue(com.example.picospatialdemo.pa7f3c912.ui.voice.components.availableGestures(setOf("nod")).isEmpty())
    }

    @Test
    fun followUserGazeDefaultsOnAndToggles() {
        assertTrue(viewModel.uiState.value.followUserGaze)
        viewModel.onEvent(Event.FollowUserGaze(false))
        assertFalse(viewModel.uiState.value.followUserGaze)
        viewModel.onEvent(Event.FollowUserGaze(true))
        assertTrue(viewModel.uiState.value.followUserGaze)
    }

    @Test
    fun feelingFromSpeechRecognizesWhalePrefixesAndTeasing() {
        assertEquals(Feeling.BASHFUL, Feeling.fromSpeech("大肥鱼，你真棒"))
        assertEquals(Feeling.CARING, Feeling.fromSpeech("大肥鱼，今天好累"))
        assertEquals(Feeling.BASHFUL, Feeling.fromSpeech("蓝色大肥鱼"))
        assertEquals(Feeling.BASHFUL, Feeling.fromSpeech("鲸鱼娘，你好胖！"))
    }

    @Test
    fun onlyOfferRestDuringAnIdleConnectedAgentSession() = runTest {
        runCurrent()
        viewModel.onEvent(Event.RestOpportunity)
        assertEquals(0, fakeRepo.restChecks)
        fakeRepo.emit(VoiceBridgeEvent.AgentReady(true, ""))
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "OK"))
        runCurrent()
        viewModel.onEvent(Event.RestOpportunity)
        assertEquals(1, fakeRepo.restChecks)
        viewModel.onEvent(Event.DraftTextChanged("正在输入"))
        viewModel.onEvent(Event.RestOpportunity)
        viewModel.onEvent(Event.DraftTextChanged(""))
        viewModel.onEvent(Event.BreakReminders(true))
        viewModel.onEvent(Event.RestOpportunity)
        assertEquals(1, fakeRepo.restChecks)
    }

    @Test
    fun remindersAreOptInAndNeverInterrupt() = runTest {
        runCurrent()
        viewModel.onEvent(Event.BreakDue)
        runCurrent()
        assertNull(viewModel.uiState.value.preview)
        viewModel.onEvent(Event.BreakReminders(true))
        fakeRepo.emit(VoiceBridgeEvent.Pet(PetMood.SPEAKING))
        runCurrent()
        viewModel.onEvent(Event.BreakDue)
        runCurrent()
        assertNull(viewModel.uiState.value.preview)
        fakeRepo.emit(VoiceBridgeEvent.Pet(PetMood.IDLE))
        runCurrent()
        viewModel.onEvent(Event.BreakDue)
        runCurrent()
        assertTrue(viewModel.uiState.value.preview?.isBreak == true)
        viewModel.onEvent(Event.BreakReminders(false))
        assertNull(viewModel.uiState.value.preview)
        assertTrue(viewModel.uiState.value.transcripts.isEmpty())
    }

    @Test
    fun stageDragIsBoundedAndInvalidSamplesAreIgnored() {
        val origin = StageOffset()
        val moved = origin.move(200f, -200f, 100f, 420f, 380f)
        assertEquals(StageOffset(50f, -30f, 48f), moved)
        assertEquals(moved, moved.move(Float.NaN, 0f, 0f, 420f, 380f))
        assertEquals(origin, moved.move(0f, 0f, -48f, 300f, 260f))
    }

    @Test
    fun cancelledTaskKeepsLogAndShowsStopped() = runTest {
        runCurrent()
        val id = "c".repeat(32)
        val tasks = TaskRecovery()
        tasks.select("ws://first")
        tasks.observe("run_codex_task", id, "running", true)
        tasks.observe("run_codex_task", id, "cancelled", true)
        assertEquals(listOf(id), tasks.consoles())
        assertTrue(tasks.snapshot().isEmpty())
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_codex_task", "cancelled", "[3.1s] 已停止", id, true))
        runCurrent()
        assertEquals("Codex 已停止 [3.1s]", viewModel.uiState.value.taskNotice)
        assertEquals(id, viewModel.uiState.value.noticeConsoleId)
    }

    @Test
    fun finishedLogsAreSeparateFromWorkAndBoundToAddress() {
        val tasks = TaskRecovery()
        tasks.select("ws://first")
        val id = "1".repeat(32)
        tasks.observe("run_codex_task", id, "done", true)
        tasks.select("ws://first")
        assertEquals(listOf(id), tasks.consoles())
        assertTrue(tasks.snapshot().isEmpty())
        tasks.retainConsoles(setOf(id), emptySet())
        assertTrue(tasks.consoles().isEmpty())
        tasks.observe("run_codex_task", id, "error", true)
        tasks.select("ws://second")
        assertTrue(tasks.consoles().isEmpty())
    }

    @Test
    fun reconnectRestoresAccessWithoutReplayingNoticesOrOverwritingResults() = runTest {
        runCurrent()
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_codex_task", "done", "result", "a", true))
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_codex_task", "error", "failed", "b", true))
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.DISCONNECTED, "lost"))
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        fakeRepo.emit(VoiceBridgeEvent.ConsoleAccess(setOf("a", "b"), setOf("a")))
        runCurrent()
        val state = viewModel.uiState.value
        assertTrue(state.toolActivities.first().cli)
        assertTrue(state.toolActivities.last().expired)
        assertEquals("failed", state.toolActivities.last().summary)
        assertEquals("", state.taskNotice)
    }

    @Test
    fun onlyPendingCodexIdsFollowTheSameComputer() {
        val tasks = TaskRecovery()
        val id = "a".repeat(32)
        tasks.select("ws://first")
        tasks.observe("run_codex_task", id, "running")
        tasks.observe("run_codex_task", id, "running")
        tasks.observe("run_dev_command", "b".repeat(32), "running")
        tasks.select("ws://first")
        assertEquals(listOf(id), tasks.snapshot())
        tasks.observe("run_codex_task", id, "done")
        assertTrue(tasks.snapshot().isEmpty())
        tasks.observe("run_codex_task", id, "running")
        tasks.select("ws://second")
        assertTrue(tasks.snapshot().isEmpty())
        tasks.observe("run_codex_task", id, "running")
        tasks.select(null)
        assertTrue(tasks.snapshot().isEmpty())
    }

    @Test
    fun shortReactionsRespectExplicitGesturesAndListening() {
        assertEquals(Feeling.CALM, Feeling.fromSpeech("我没说你真棒"))
        assertEquals(Feeling.CARING, Feeling.fromSpeech("奶蛙，今天好累！"))
        assertEquals(PetMove.hug, reaction(Feeling.CARING, IdleStyle.NORMAL, null, true, false))
        assertNull(reaction(Feeling.CARING, IdleStyle.QUIET, null, true, false))
        assertNull(reaction(Feeling.DELIGHTED, IdleStyle.NORMAL, null, false, false))
        assertEquals(PetMove.wave, reaction(Feeling.CARING, IdleStyle.NORMAL, "wave", true, false))
        assertEquals(listOf("idle"), idleCycle(IdleStyle.QUIET, Feeling.DELIGHTED, 999999).map { it.first })
        assertTrue(idleCycle(IdleStyle.PLAYFUL, Feeling.CALM, 120000).any { it.first == "wave" })
        assertTrue(idleCycle(IdleStyle.NORMAL, Feeling.CALM, 360000).any { it.first == "sleep" })
    }

    @Test
    fun newerReactionsReplaceOldTimersAndRepeatedTaskEventsAreIgnored() = runTest {
        runCurrent()
        fakeRepo.emit(VoiceBridgeEvent.Transcript(SpeakerRole.USER, "奶蛙，你真可爱！"))
        runCurrent()
        assertEquals(Feeling.BASHFUL, viewModel.uiState.value.feeling)
        advanceTimeBy(30000)
        val done = VoiceBridgeEvent.ToolUpdate("run_codex_task", "done", "ok", "a")
        fakeRepo.emit(done)
        runCurrent()
        assertEquals("Codex 已完成", viewModel.uiState.value.taskNotice)
        val id = viewModel.uiState.value.reactionId
        fakeRepo.emit(done)
        advanceTimeBy(31000)
        assertEquals("", viewModel.uiState.value.taskNotice)
        assertEquals(id, viewModel.uiState.value.reactionId)
        assertEquals(Feeling.RELIEVED, viewModel.uiState.value.feeling)
        advanceUntilIdle()
        assertEquals(Feeling.CALM, viewModel.uiState.value.feeling)
        fakeRepo.emit(done.copy(status = "error", callId = "b"))
        runCurrent()
        assertEquals(Feeling.PUZZLED, viewModel.uiState.value.feeling)
        viewModel.onEvent(Event.ClearFeedClicked)
        assertEquals(Feeling.CALM, viewModel.uiState.value.feeling)
    }

    @Test
    fun idleStylesRetainBreathingAndDoNotRepeatGesturesWithinCycle() {
        val styles = com.example.picospatialdemo.pa7f3c912.ui.voice.IdleStyle.entries
        assertEquals(listOf("idle" to 7200L), styles.first().cycle())
        for (style in styles) {
            val cycle = style.cycle()
            assertEquals("idle", cycle.first().first)
            val gestures = cycle.filter { it.first != "idle" }
            assertEquals(gestures.size, gestures.distinct().size)
            gestures.forEach { (id, ms) -> assertEquals(PetMove.valueOf(id).ms, ms) }
        }
    }

    @Test
    fun previewCorrectsSmallClockDriftWithoutSkippingAfterSuspension() = runTest {
        var drift = 0L
        val model = VoiceViewModel(fakeRepo) { testDispatcher.scheduler.currentTime + drift }
        model.onEvent(Event.PlayMoves(listOf(PetMove.nod, PetMove.hug, PetMove.fly)))
        runCurrent()
        drift += 80
        advanceTimeBy(1200)
        runCurrent()
        assertEquals(PetMove.hug, model.uiState.value.preview?.move)
        drift += 60000
        advanceTimeBy(2720)
        runCurrent()
        assertEquals(PetMove.fly, model.uiState.value.preview?.move)
        advanceTimeBy(2800)
        assertEquals(PetMove.fly, model.uiState.value.preview?.move)
        advanceUntilIdle()
        assertNull(model.uiState.value.preview)
    }

    @Test
    fun previewRepeatsAndYieldsToSpeech() = runTest {
        runCurrent()
        viewModel.onEvent(Event.DraftTextChanged("保留"))
        viewModel.onEvent(Event.PlayMoves(listOf(PetMove.wave, PetMove.wave), loop = true))
        runCurrent()
        val first = checkNotNull(viewModel.uiState.value.preview)
        advanceTimeBy(2400)
        runCurrent()
        val second = checkNotNull(viewModel.uiState.value.preview)
        assertEquals(2, second.number)
        assertTrue(second.serial > first.serial)
        advanceTimeBy(2400)
        runCurrent()
        assertEquals(1, viewModel.uiState.value.preview?.number)
        fakeRepo.emit(VoiceBridgeEvent.Pet(PetMood.LISTENING))
        runCurrent()
        viewModel.onEvent(Event.PlayMoves(PetMove.demo))
        advanceUntilIdle()
        assertNull(viewModel.uiState.value.preview)
        assertEquals("保留", viewModel.uiState.value.draftText)
        assertTrue(viewModel.uiState.value.transcripts.isEmpty())
    }

    @Test
    fun previewCanBeReplacedStoppedAndRestored() = runTest {
        val moves = PetMove.restore("wave,invalid,clap")
        assertEquals(listOf(PetMove.wave, PetMove.clap), moves)
        assertEquals(12, PetMove.restore("wave,".repeat(99)).size)
        assertTrue(PetMove.restore("").isEmpty())
        viewModel.onEvent(Event.PlayMoves(moves, loop = true))
        runCurrent()
        viewModel.onEvent(Event.PlayMoves(listOf(PetMove.hug)))
        runCurrent()
        assertEquals(PetMove.hug, viewModel.uiState.value.preview?.move)
        advanceUntilIdle()
        assertNull(viewModel.uiState.value.preview)
        viewModel.onEvent(Event.PlayMoves(moves, loop = true))
        runCurrent()
        viewModel.onEvent(Event.StopMoves)
        advanceUntilIdle()
        assertNull(viewModel.uiState.value.preview)
    }

    @Test
    fun mouthUsesPlaybackPositionAndClearsOnFlush() {
        val meter = SpeechEnvelope()
        val silence = ByteArray(960)
        meter.append(silence, 0, 960)
        val tone = ByteArray(960) { if (it % 2 == 1) -24 else 0 }
        meter.append(tone, 0, 244)
        meter.append(tone, 244, 716)
        assertEquals(0f, meter.level(479))
        assertEquals(1f, meter.level(480))
        assertEquals(0f, meter.level(960))
        repeat(258) { meter.append(silence, 0, 960) }
        assertEquals(0f, meter.level(480))
        meter.reset()
        meter.append(tone, 0, 66)
        assertEquals(1f, meter.level(10))
        meter.reset()
        assertEquals(0f, meter.level(10))
    }

    @Test
    fun requestedGestureEndsWhenListeningResumes() = runTest {
        fakeRepo.emit(VoiceBridgeEvent.Pet(PetMood.HAPPY, "bow"))
        advanceUntilIdle()
        assertEquals("bow", viewModel.uiState.value.action)
        fakeRepo.emit(VoiceBridgeEvent.Pet(PetMood.LISTENING))
        advanceUntilIdle()
        assertNull(viewModel.uiState.value.action)
        assertEquals(PetMood.LISTENING, viewModel.uiState.value.mood)
    }

    @Test
    fun performanceTracksTwoBeatsAndResetsOnInterrupt() {
        val line = "嘎嘎滴辣虾！"
        assertEquals(Act.GAGA, petAct(PetMood.SPEAKING, line, null))
        assertEquals(Act.GAGA, petAct(PetMood.IDLE, "", "naiwa-gaga.wav"))
        assertEquals(Act.LISTEN, petAct(PetMood.LISTENING, line, null))
        assertEquals(Act.DANCE, petAct(PetMood.SPEAKING, "左扭扭，右扭扭，$line", null))
        assertTrue(poseAt(Act.GAGA, 90).yaw > 0 && poseAt(Act.GAGA, 275).yaw < 0)
        assertTrue(poseAt(Act.GAGA, 1000).lift > 20)
        assertEquals(0f, poseAt(Act.GAGA, 1300).lift)
    }

    @Test
    fun tapPreservesUnsentDraft() = runTest {
        viewModel.onEvent(Event.DraftTextChanged("未发送"))
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        advanceUntilIdle()
        viewModel.onEvent(Event.PlaySignature)
        assertEquals("说口头禅", fakeRepo.sentText)
        assertEquals("未发送", viewModel.uiState.value.draftText)
    }

    @Test
    fun audioEngineFadeInSmoothsLeadingEdgeWithoutMutatingInput() {
        val sampleCount = 600
        val pcm = ByteArray(sampleCount * 2)
        for (i in 0 until sampleCount) {
            pcm[i * 2] = (10000 and 0xFF).toByte()
            pcm[i * 2 + 1] = ((10000 shr 8) and 0xFF).toByte()
        }
        val faded = VoiceAudioEngine.applyFadeInPcm16(pcm, sampleRate = 24000, fadeMs = 15)
        val firstSample = ((faded[1].toInt() shl 8) or (faded[0].toInt() and 0xFF))
        val tailIdx = (sampleCount - 1) * 2
        val lastSample = ((faded[tailIdx + 1].toInt() shl 8) or (faded[tailIdx].toInt() and 0xFF))
        val origFirst = ((pcm[1].toInt() shl 8) or (pcm[0].toInt() and 0xFF))
        assertEquals(0, firstSample)
        assertEquals(10000, lastSample)
        assertEquals(10000, origFirst)
    }

    @Test
    fun pairingCryptoRoundTripsAndFailsClosedOnTamper() {
        val keyGen = javax.crypto.KeyGenerator.getInstance("AES").apply { init(256) }
        val key = keyGen.generateKey()
        val cred = PairedCredential(token = "tok_0123456789abcdef", hostId = "host_123")
        val encoded = PairingCrypto.encrypt(key, PairingCrypto.encodeCredential(cred), PairingCrypto.randomIv())
        val decoded = PairingCrypto.decodeCredential(PairingCrypto.decrypt(key, encoded)!!)
        assertEquals(cred, decoded)

        val credWithFp = PairedCredential(token = "tok_0123456789abcdef", hostId = "host_123", certFingerprint = "ab".repeat(32))
        val encFp = PairingCrypto.encrypt(key, PairingCrypto.encodeCredential(credWithFp), PairingCrypto.randomIv())
        assertEquals(credWithFp, PairingCrypto.decodeCredential(PairingCrypto.decrypt(key, encFp)!!))

        val tamperedBytes = java.util.Base64.getDecoder().decode(encoded)
        tamperedBytes[tamperedBytes.lastIndex] = (tamperedBytes.last().toInt() xor 0xFF).toByte()
        val tampered = java.util.Base64.getEncoder().encodeToString(tamperedBytes)
        assertNull(PairingCrypto.decrypt(key, tampered))
        assertNull(PairingCrypto.decrypt(key, "not-valid-base64!!!"))
    }

    @Test
    fun pairingStoreAndRepositoryUnpairClearCredentials() {
        val store = InMemoryPairingStore(deviceId = "device_test_12345678")
        val repo = BridgeVoiceRepository(pairingStore = store)
        val addr = "192.0.2.10:8765"
        assertFalse(repo.isPaired(addr))
        store.save("wss://$addr", PairedCredential(token = "token_0123456789abcdef", hostId = "host1"))
        assertTrue(repo.isPaired(addr))
        repo.unpair(addr)
        assertFalse(repo.isPaired(addr))
        repo.release()
    }

    @Test
    fun taskRecoveryFollowsVerifiedHostAcrossNetworkChangeAndBlocksWrongHost() {
        val recovery = TaskRecovery()
        val id = "a".repeat(32)
        recovery.select("wss://192.168.1.10:8765")
        assertTrue(recovery.verifyHost("host_alpha"))
        recovery.observe("run_codex_task", id, "running", cli = true)

        // Same verified host on a new IP keeps pending task IDs.
        recovery.select("wss://192.168.2.20:8765")
        assertTrue(recovery.verifyHost("host_alpha"))
        assertEquals(listOf(id), recovery.snapshot())

        // Impostor host on the same IP fails verification and must not receive task IDs.
        assertFalse(recovery.verifyHost("host_impostor"))
        recovery.clearPendingAndConsoles()
        assertTrue(recovery.snapshot().isEmpty())
    }

    @Test
    fun recoveryNeedsSameCertificateEvenWithSameHostId() {
        val recovery = TaskRecovery()
        val store = InMemoryPairingStore(deviceId = "device_test_12345678")
        val first = "wss://192.168.1.10:8765"
        val second = "wss://192.168.2.20:8877"
        val pin = "ab".repeat(32)
        store.save(first, PairedCredential(token = "token", hostId = "pc", certFingerprint = pin))
        recovery.select(first)
        assertTrue(recovery.verifyHost("pc", pin))
        recovery.observe("run_codex_task", "a".repeat(32), "running")
        recovery.select(second)
        assertNull(store.get(second))
        assertFalse(recovery.verifyHost("pc", "cd".repeat(32)))
        assertFalse(recovery.verifyHost("pc", ""))
        assertFalse(recovery.verifyHost("", pin))
        assertTrue(recovery.verifyHost("pc", pin))
        assertEquals(1, recovery.snapshot().size)
        val newPin = "cd".repeat(32)
        assertTrue(recovery.switchHost("pc", newPin))
        assertTrue(recovery.snapshot().isEmpty())
        recovery.observe("run_codex_task", "b".repeat(32), "running")
        assertFalse(recovery.verifyHost("pc", pin))
        assertTrue(recovery.verifyHost("pc", newPin))
    }

    @Test
    fun pairingStoreFindsCredentialByHostId() {
        val store = InMemoryPairingStore(deviceId = "device_test_12345678")
        val cred = PairedCredential(token = "tok_abcdef1234567890", hostId = "host_alpha", certFingerprint = "cd".repeat(32))
        store.save("wss://192.168.1.10:8765", cred)
        assertEquals(cred, store.findByHostId("host_alpha"))
        assertNull(store.findByHostId("host_other"))
    }

    @Test
    fun pairingRejectionStopsAutoRetryAndUnpairClearsState() = runTest {
        runCurrent()
        viewModel.onEvent(Event.ConnectClicked)
        fakeRepo.emit(VoiceBridgeEvent.PairingState(paired = false, code = "123456"))
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.PAIRING, "配对码 123456"))
        runCurrent()
        assertEquals(ConnectionPhase.PAIRING, viewModel.uiState.value.phase)
        assertEquals("123456", viewModel.uiState.value.pairingCode)

        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "电脑端已拒绝配对请求。", stopRetry = true))
        advanceTimeBy(15_000)
        runCurrent()
        assertEquals(ConnectionPhase.ERROR, viewModel.uiState.value.phase)
        assertEquals("", viewModel.uiState.value.pairingCode)
        assertEquals(1, fakeRepo.connections)

        fakeRepo.paired = true
        viewModel.onEvent(Event.ServerAddressChanged("192.0.2.20:8765"))
        assertTrue(viewModel.uiState.value.isPaired)
        viewModel.onEvent(Event.UnpairClicked)
        assertFalse(viewModel.uiState.value.isPaired)
        assertFalse(fakeRepo.paired)
    }

    @Test
    fun taskStatesKeepSingleRecordPerIdAndDoNotResendWhenUnknown() = runTest {
        runCurrent()
        val id = "c".repeat(32)
        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTED, "ready"))
        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_codex_task", "awaiting_approval", "等待电脑确认", id, true))
        runCurrent()
        assertEquals(1, viewModel.uiState.value.toolActivities.size)
        assertEquals("awaiting_approval", viewModel.uiState.value.toolActivities[0].status)
        assertTrue(viewModel.uiState.value.taskNotice.contains("等待电脑确认"))

        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_codex_task", "running", "[1s] Codex\n执行中 · git status", id, true))
        runCurrent()
        assertEquals(1, viewModel.uiState.value.toolActivities.size)
        assertEquals("running", viewModel.uiState.value.toolActivities[0].status)

        fakeRepo.emit(VoiceBridgeEvent.Status(ConnectionPhase.DISCONNECTED, "lost"))
        runCurrent()
        assertEquals(1, viewModel.uiState.value.toolActivities.size)
        assertEquals("unknown", viewModel.uiState.value.toolActivities[0].status)

        fakeRepo.emit(VoiceBridgeEvent.ToolUpdate("run_codex_task", "done", "[5s] done", id, true))
        runCurrent()
        assertEquals(1, viewModel.uiState.value.toolActivities.size)
        assertEquals("done", viewModel.uiState.value.toolActivities[0].status)
    }

    @Test
    fun audioTurnGuardDropsStaleFramesAndAcksFreshTurnOnce() {
        val guard = AudioTurnGuard()
        guard.onTurnStart(turnId = 1L, nowNs = 1_000_000L)
        assertEquals(5L, guard.acceptAudioChunk(nowNs = 6_000_000L))
        assertNull(guard.acceptAudioChunk(nowNs = 7_000_000L))

        guard.onInterrupt(turnId = 1L)
        assertEquals(-1L, guard.acceptAudioChunk(nowNs = 8_000_000L))

        guard.onTurnStart(turnId = 2L, nowNs = 10_000_000L)
        assertEquals(12L, guard.acceptAudioChunk(nowNs = 22_000_000L))
        assertNull(guard.acceptAudioChunk(nowNs = 23_000_000L))
    }

    @Test
    fun chooseNonRepeatingMoveAvoidsRepetitionAndGuardsStaticAvatar() {
        val pool = listOf(PetMove.nod, PetMove.wink, PetMove.wave)
        val first = com.example.picospatialdemo.pa7f3c912.ui.voice.chooseNonRepeatingMove(pool, emptyList(), hasMotion = true)
        assertEquals(PetMove.nod, first)

        val second = com.example.picospatialdemo.pa7f3c912.ui.voice.chooseNonRepeatingMove(pool, listOf(PetMove.nod), hasMotion = true)
        assertEquals(PetMove.wink, second)

        val lru = com.example.picospatialdemo.pa7f3c912.ui.voice.chooseNonRepeatingMove(pool, listOf(PetMove.wink, PetMove.wave, PetMove.nod), hasMotion = true)
        assertEquals(PetMove.wink, lru)

        val staticResult = com.example.picospatialdemo.pa7f3c912.ui.voice.chooseNonRepeatingMove(pool, emptyList(), hasMotion = false)
        assertNull(staticResult)
    }

    @Test
    fun audioTurnGuardRejectsOldTurnWithinConnectionAndAllowsTurnOneAfterReset() {
        val guard = AudioTurnGuard()
        guard.onTurnStart(turnId = 4L, nowNs = 1_000_000L)
        guard.onInterrupt(turnId = 4L)
        // Same connection: turn 3 and turn 4 remain blocked.
        guard.onTurnStart(turnId = 3L, nowNs = 1_500_000L)
        assertEquals(-1L, guard.acceptAudioChunk(nowNs = 1_800_000L))

        // After connection reset, turn 1 is accepted once with 1 ms delay.
        guard.reset()
        guard.onTurnStart(turnId = 1L, nowNs = 2_000_000L)
        assertEquals(1L, guard.acceptAudioChunk(nowNs = 3_000_000L))
        assertNull(guard.acceptAudioChunk(nowNs = 3_500_000L))
    }

    @Test
    fun toolActionHintCoversAllTaskStates() {
        fun hint(status: String) = com.example.picospatialdemo.pa7f3c912.ui.voice.components.toolActionHint(
            com.example.picospatialdemo.pa7f3c912.domain.model.ToolActivity(1L, "run_codex_task", status, ""),
        )
        assertTrue(hint("awaiting_approval").contains("审批卡"))
        assertTrue(hint("running").contains("查看 CLI"))
        assertTrue(hint("cancelling").contains("等待进程"))
        assertTrue(hint("cancelled").contains("已确认停止"))
        assertTrue(hint("denied").contains("未执行"))
        assertTrue(hint("expired").contains("未执行"))
        assertTrue(hint("error").contains("执行失败"))
        assertTrue(hint("unknown").contains("不会自动复跑"))
        assertTrue(hint("unverifiable").contains("不会自动复跑"))
        assertEquals("已完成", hint("done"))
    }

    @Test
    fun stageOffsetSerializeParseAndClampStaySafe() {
        val original = StageOffset(24.5f, -18.25f, 12f)
        val restored = StageOffset.parse(original.serialize())
        assertEquals(original, restored)

        assertEquals(StageOffset(), StageOffset.parse(null))
        assertEquals(StageOffset(), StageOffset.parse("bad-data"))
        assertEquals(StageOffset(), StageOffset.parse("NaN,0,0"))
        assertEquals(StageOffset(), StageOffset.parse("0,Infinity,0"))

        val clamped = StageOffset.parse("999,-999,999")
        assertEquals(StageOffset(80f, -40f, 48f), clamped)
        assertEquals(StageOffset(0f, 0f, 48f), clamped.clamp(300f, 300f))
    }
}

private class FakeVoiceAgentRepository : VoiceAgentRepository {
    private val _events = MutableSharedFlow<VoiceBridgeEvent>(extraBufferCapacity = 32)
    override val events: Flow<VoiceBridgeEvent> = _events

    var paired = false
    override fun isPaired(serverAddress: String): Boolean = paired
    override fun unpair(serverAddress: String) { paired = false }

    var lastConnectedAddress: String? = null
    var sentText: String? = null
    var images = 0
    var version = -1L
    override fun requestConsole(id: String, mode: String, version: Long, cancel: Boolean): Boolean {
        this.version = version
        return true
    }
    override fun sendImage(question: String, jpeg: String): Boolean {
        images++
        return true
    }
    var lastMuted: Boolean? = null

    suspend fun emit(event: VoiceBridgeEvent) {
        _events.emit(event)
    }

    override fun connect(serverAddress: String) {
        connections++
        lastConnectedAddress = serverAddress
    }

    var connections = 0
    var clips = emptySet<String>()
    override fun reportMotion(id: String, clips: Set<String>) { this.clips = clips }
    var restChecks = 0
    override fun restOpportunity() { restChecks++ }
    var retries = 0
    override fun retryVoice() { retries++ }

    override fun disconnect() = Unit

    override fun setMuted(muted: Boolean) {
        lastMuted = muted
    }

    var acceptText = true
    override fun sendText(text: String): Boolean {
        if (acceptText) sentText = text
        return acceptText
    }

    override fun release() = Unit
}
