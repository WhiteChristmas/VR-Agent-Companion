package com.example.picospatialdemo.pa7f3c912

import com.example.picospatialdemo.pa7f3c912.ui.voice.AvatarAsset
import com.example.picospatialdemo.pa7f3c912.ui.voice.CompanionRole
import com.example.picospatialdemo.pa7f3c912.ui.voice.Headwear
import com.example.picospatialdemo.pa7f3c912.ui.voice.ModelPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.Outfit
import com.example.picospatialdemo.pa7f3c912.ui.voice.StageModel
import com.example.picospatialdemo.pa7f3c912.ui.voice.WhaleInfo
import com.example.picospatialdemo.pa7f3c912.ui.voice.modelDigest
import com.example.picospatialdemo.pa7f3c912.ui.voice.selectStageModel
import com.example.picospatialdemo.pa7f3c912.ui.voice.versionDiagnostics
import com.example.picospatialdemo.pa7f3c912.ui.voice.whaleVersion
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class StageModelTest {
    private val whale = CompanionRole.WHALE
    private val baseline = StageModel(AvatarAsset.WHALE_PORTRAIT, false, ModelPhase.READY, WhaleInfo("19", true))
    private val all = AvatarAsset.entries.map { it.file }.toSet()

    @Test fun simultaneousVersionsRemainDistinguishableWithoutPaths() {
        val tag = versionDiagnostics(whale, baseline, "0123456789ab", "403012f81834", "clean")
        val submitted = versionDiagnostics(whale, baseline, "0123456789ab", "ce29064a3efb", "dirty")
        assertNotEquals(tag, submitted)
        assertTrue(submitted.contains("ce29064a3efb") && submitted.contains("含本地修改"))
        assertTrue(tag.contains("V19") && tag.contains("0123456789ab"))
        assertTrue(tag.contains(BuildConfig.VERSION_NAME) && tag.contains(BuildConfig.VERSION_CODE.toString()))
        val unknown = versionDiagnostics(whale, baseline, "usb-id-very-private", "C:/private/.git", "clean")
        assertTrue(unknown.contains("源码  未知") && unknown.contains("SHA-256  未知"))
        assertFalse(unknown.contains("private"))
    }

    @Test fun supportsFractionalWhaleVersionsWithoutPrintingUnexpectedMetadata() {
        for (v in listOf("19", "30.41", "55", "56.1")) assertEquals(v, whaleVersion("Whale portrait study $v"))
        for (raw in listOf(null, "V55", "Whale portrait study 55\nname", "Whale portrait study 56x1", "file://private"))
            assertNull(whaleVersion(raw))
    }

    @Test fun diagnosticsNeverClaimSuccessWithStaleMetadata() {
        for (phase in listOf(ModelPhase.LOADING, ModelPhase.FAILED)) {
            val report = versionDiagnostics(whale, baseline.copy(phase = phase), "0123456789ab")
            assertFalse(report.contains("V19") || report.contains("0123456789ab"))
        }
        val report = versionDiagnostics(whale, StageModel(AvatarAsset.WHALE, true, ModelPhase.READY), "0123456789ab")
        assertTrue(report.contains("已回退") && report.contains("whale.glb"))
        assertFalse(report.contains("portrait"))
    }

    @Test fun readsDigestAcrossBufferBoundary() = runTest {
        assertEquals("ba7816bf8f01", modelDigest("abc".byteInputStream()))
        assertNotEquals(modelDigest(ByteArray(65536).inputStream()), modelDigest(ByteArray(65537).inputStream()))
    }

    @Test fun distinguishesSixOutfitsAndFallsBackWithoutRetryingBrokenModels() {
        val files = all - AvatarAsset.CLASSIC_ZERO.file - AvatarAsset.NAIWA_PORTRAIT.file
        val variants = listOf(AvatarAsset.CLASSIC, AvatarAsset.CAP, AvatarAsset.PHONES,
            AvatarAsset.STUDIO, AvatarAsset.STUDIO_CAP, AvatarAsset.STUDIO_PHONES)
        for (studio in listOf(false, true)) for (hat in Headwear.entries) {
            val outfit = Outfit(hat, studio)
            val asset = variants[outfit.frame.toInt()]
            val selected = selectStageModel(CompanionRole.NAIWA, outfit, files, emptySet())
            assertEquals(StageModel(asset, false), selected)
        }
        val hat = Outfit(Headwear.CAP)
        val failed = mutableSetOf(AvatarAsset.CAP)
        for (next in listOf(AvatarAsset.CLASSIC, AvatarAsset.REFINED, AvatarAsset.BASIC)) {
            assertEquals(StageModel(next, true), selectStageModel(CompanionRole.NAIWA, hat, files, failed))
            failed += next
        }
        assertEquals(ModelPhase.FAILED, selectStageModel(CompanionRole.NAIWA, hat, files, failed).phase)
    }

    @Test fun absentOptionalPortraitIsNormalButLoadFailureIsVisible() {
        val roleFiles = all - AvatarAsset.WHALE_PORTRAIT.file
        assertEquals(StageModel(AvatarAsset.WHALE, false), selectStageModel(whale, Outfit(), roleFiles, emptySet()))
        assertEquals(StageModel(AvatarAsset.WHALE, true), selectStageModel(whale, Outfit(), all, setOf(AvatarAsset.WHALE_PORTRAIT)))
        assertEquals(StageModel(AvatarAsset.DRAGON_PORTRAIT, false), selectStageModel(CompanionRole.DRAGON, Outfit(), all, emptySet()))
        assertEquals(StageModel(AvatarAsset.DRAGON, true), selectStageModel(CompanionRole.DRAGON, Outfit(), all, setOf(AvatarAsset.DRAGON_PORTRAIT)))
    }
}
