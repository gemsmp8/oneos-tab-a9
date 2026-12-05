package com.fahadali.oneos.core.model

/**
 * Primary action shown after setup stops or fails. An interrupted guest session must offer
 * recovery before a kept-data update can continue.
 */
enum class SetupPrimaryAction {
    HIDDEN,
    RETRY_UPDATE,
    RESTORE_AND_RESUME,
    FIX,
}

object SetupPrimaryActionPolicy {
    /**
     * [fixAction] is the raw plain-message action. Keep it even if the label is missing so a
     * malformed restore message can never fall through to a retry that skips host recovery.
     */
    fun select(
        terminal: Boolean,
        keepsData: Boolean,
        fixAction: FixAction?,
        hasActionLabel: Boolean,
    ): SetupPrimaryAction {
        if (!terminal) return SetupPrimaryAction.HIDDEN

        if (fixAction == FixAction.RESTORE) {
            return if (hasActionLabel) SetupPrimaryAction.RESTORE_AND_RESUME else SetupPrimaryAction.HIDDEN
        }
        if (fixAction == FixAction.DOWNLOAD_AGAIN || fixAction == FixAction.CHOOSE_FILE) {
            return if (hasActionLabel) SetupPrimaryAction.FIX else SetupPrimaryAction.HIDDEN
        }

        // Other kept-data failures use the normal update retry. The root preflight still rechecks
        // all recovery and compatibility gates before writing anything.
        if (keepsData) return SetupPrimaryAction.RETRY_UPDATE

        if (fixAction != null && fixAction != FixAction.NONE && fixAction != FixAction.ACKNOWLEDGE && hasActionLabel) {
            return SetupPrimaryAction.FIX
        }
        return SetupPrimaryAction.HIDDEN
    }
}
