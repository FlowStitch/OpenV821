# Operate the camera

Open the dashboard through the [SSH tunnel](../installation/README.md#connect). Closing its browser tabs releases the preview clients. Use **Stop Video** to stop a browser preview, and **Start / Apply Settings** to start or restart it. The pipeline takes 640×360 NV12 from `/dev/video4` and produces software MJPEG. Use one live preview client at a time.

Set red and blue balance to zero and enable **Expand color range** for the baseline appearance. Automatic exposure, gain and software white balance are enabled in the baseline backend. Adjust red or blue for visible casts, then click **Start / Apply Settings**. Changes apply to the active preview request. A refresh restores the dashboard defaults.

## PTZ

Positive X is right and positive Y is up. Horizontal commands stay between −800 and +800 steps. Vertical commands stay between −450 and +150 steps. The dashboard arrows request 50-step moves. **HOME** requests 0:0 and **STOP** requests an immediate motor stop.

For first-time calibration, set the camera pointing straight ahead and level using a safe position for that mechanism. Clear obstructions and avoid forcing a powered motor. Select **Calibrate 0:0 — Center & Level** with the view physically aligned and confirm. Verify direction with small moves. The stored position represents motor steps. Missed steps, obstruction or unexpected power loss can invalidate physical alignment. Recalibrate if the camera reports uncertain position or movement disagrees with the dashboard.

Enter a preset name using up to 32 letters, digits, dashes or underscores. **Save** records the current position. **Recall** moves to that position and **List Presets** lists saved names. Position state and presets are private per-camera SD files. FAT32 preset names are case-insensitive. Recheck old presets if you change the center.

## Illumination and reboot

**White LED** and **IR LED** request a short test pulse and restore the prior GPIO level. **Read GPIO Status** displays the mapped pin readings. IR-cut control remains experimental and has no dashboard command.

Stop the preview and finish or stop any PTZ movement. Connect to shell SSH on port 2222 and run `sync; reboot`. Reopen the SSH tunnel after reboot and check that the camera retained its calibration and presets.
