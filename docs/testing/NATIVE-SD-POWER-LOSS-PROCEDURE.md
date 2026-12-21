# Physical FAT32 interruption procedure

This procedure requires separate operator approval for each physical power
cut. Use the identified disposable WYZE qualification card and keep both
working SD cards aside. First complete a normal preparation boot and a
subsequent boot that verifies and reuses the generated pair.

## Setup and exact interruption

Use the camera's already documented serial console as an output-only record
during the test. The operator uses the external low-voltage DC power switch
or disconnects the camera's low-voltage supply connector. Keep the camera
assembled. Power loss is physical. A network disconnect, terminating a
process, and shutting down cleanly are separate tests.

Build a test-only copy of the same RV32 preparer with one serial checkpoint
and a pause. Keep the unmodified production binary, its hash, and the
qualified card contents available on the workstation. With the camera
powered off, identify the disposable card by its serial before temporarily
replacing the preparer and removing only its generated qualification output.
Obtain approval for that reset and the planned interruption. Prepare the
two boundaries as separate trials:

| Trial | Test-only checkpoint and operator action |
| --- | --- |
| Staging | After the first module file has been written and synced, before writing the second, print a staging checkpoint on the serial console and pause. Cut the camera's external DC power only after observing that checkpoint. |
| Publication | After both files and the staging directory are synced, immediately after the atomic rename and before the parent FAT directory sync, print a publication checkpoint on the serial console and pause. Cut DC power only after this checkpoint. |

The checkpoint must not write to the SD, trigger a global sync, or modify
the active module state. If serial is unavailable or the intended checkpoint
cannot be proven, stop before cutting power. One successful recovery at
each boundary is evidence about only those interrupted writes and that
specific card. A host-side checker may read the powered-off card for
evidence, but any scan, repair, or cleanup that writes to it must be
reported as a separate intervention.

## Recovery and evidence

1. Wait until the unit is fully unpowered. On the workstation, verify the
   card serial, preserve an inventory and available startup log, then
   restore and verify the unmodified production preparer. Preserve the
   interrupted staging and output directories for the next boot.
2. Boot the same qualification card normally. A staging interruption should
   leave no published pair; the production bootstrap should ignore any
   orphan and generate a verified pair. At the publication boundary, the
   card may present a complete pair or no published pair. Verify the pair
   before any module load. An incomplete published pair, read-only or corrupt
   FAT, or an unbootable card is a recovery failure even if the loader
   rejects the broken state safely.
3. Capture the checkpoint and the next boot log, any filesystem warnings,
   and both output hashes. Check both pinned SSH listeners, the dashboard,
   and a short decoded MJPEG sample. If recovery fails, power off and
   restore the working card. Record the failure before repairing the
   disposable card.

The earlier RAM-backed process interruption test and any normal two-boot SD
test are distinct from this physical power-loss procedure.
