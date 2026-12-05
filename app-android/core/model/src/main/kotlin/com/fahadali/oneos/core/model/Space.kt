package com.fahadali.oneos.core.model

/**
 * Free space a session needs (gate G9, docs/app/DESIGN.md section 4.3, AA17).
 * Staging: the image's unpacked size + its files + 8 GiB for first-boot guest
 * data + 1 GiB of bounded logs + 2 GiB margin (the downloaded .gz is already
 * on disk). After guest data is initialized, switching does not reserve the
 * first-boot allocation again: ART and package-manager writes can still grow
 * guest /data, so the existing 1 GiB margin remains alongside the 1 GiB log
 * cap. system.raw and current guest data are not counted as new writes.
 */
object SpaceRule {
    const val GIB: Long = 1L shl 30

    /** The Find N6 image: the device report's size when no profile matches. */
    const val TYPICAL_IMAGE_BYTES: Long = 10_276_003_840L
    const val STAGED_DATA_BYTES: Long = 8 * GIB
    const val LOGS_BYTES: Long = 1 * GIB
    const val MARGIN_BYTES: Long = 2 * GIB

    /** Free at launch: data + logs + margin, 11 GiB. */
    const val LAUNCH_BYTES: Long = STAGED_DATA_BYTES + LOGS_BYTES + MARGIN_BYTES

    /** Additional host/recovery reserve after guest /data is initialized; session logs are reserved separately. */
    const val STAGED_MARGIN_BYTES: Long = 1 * GIB

    /** Free at launch after /data/system/packages.xml exists: log cap + 1 GiB host/recovery margin. */
    const val LAUNCH_STAGED_BYTES: Long = LOGS_BYTES + STAGED_MARGIN_BYTES

    /** Free needed to switch: [LAUNCH_STAGED_BYTES] only for initialized guest data; otherwise reserve first-boot data. */
    fun launch(dataStaged: Boolean): Long = if (dataStaged) LAUNCH_STAGED_BYTES else LAUNCH_BYTES

    /** An image of [imageBytes] + data + logs + margin (the probe builds' rule, files not counted). */
    fun required(imageBytes: Long = TYPICAL_IMAGE_BYTES): Long = imageBytes + LAUNCH_BYTES

    /**
     * To stage [image] with [set]: unpacked image + files + data + logs + margin. [keepsData]: an update that keeps the
     * system's apps and data (the stage's own system.raw reused, its data already on the phone) writes no new data, so
     * logs + margin only, as a switch of a set-up system (0.5.21; a ColorOS update asked for 27.4 GB, 8 GB of it data).
     */
    fun toStage(image: ImageRef, set: PackageSet?, keepsData: Boolean = false): Long =
        image.rawBytes + (set?.approxBytes ?: 0L) + launch(keepsData)
}
