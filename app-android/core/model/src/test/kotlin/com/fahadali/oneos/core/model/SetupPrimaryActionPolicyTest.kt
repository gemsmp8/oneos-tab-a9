package com.fahadali.oneos.core.model

import org.junit.Assert.assertEquals
import org.junit.Test

class SetupPrimaryActionPolicyTest {
    @Test
    fun interruptedSessionOffersRestoreAndResumeBeforeUpdate() {
        assertEquals(
            SetupPrimaryAction.RESTORE_AND_RESUME,
            SetupPrimaryActionPolicy.select(
                terminal = true,
                keepsData = true,
                fixAction = FixAction.RESTORE,
                hasActionLabel = true,
            ),
        )
    }

    @Test
    fun restoreActionStaysHiddenUntilSetupIsTerminal() {
        assertEquals(
            SetupPrimaryAction.HIDDEN,
            SetupPrimaryActionPolicy.select(
                terminal = false,
                keepsData = true,
                fixAction = FixAction.RESTORE,
                hasActionLabel = true,
            ),
        )
    }

    @Test
    fun ordinaryKeptDataFailureCanRetryWithoutReplacingRecovery() {
        assertEquals(
            SetupPrimaryAction.RETRY_UPDATE,
            SetupPrimaryActionPolicy.select(
                terminal = true,
                keepsData = true,
                fixAction = FixAction.TRY_AGAIN,
                hasActionLabel = true,
            ),
        )
    }

    @Test
    fun recoveryNeedsAnActionLabel() {
        assertEquals(
            SetupPrimaryAction.HIDDEN,
            SetupPrimaryActionPolicy.select(
                terminal = true,
                keepsData = true,
                fixAction = FixAction.RESTORE,
                hasActionLabel = false,
            ),
        )
    }
}
