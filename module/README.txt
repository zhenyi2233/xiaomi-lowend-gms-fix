GMS Core Clean Fix (gmsfix-v6)

v6 = v5 + five missing privileged permissions for newer GMS 26.50.31.

Proof from v5 boot (v5-boot-log.txt):
- GSF was scanned from /system_ext/priv-app/GoogleServicesFramework (certs collected, no failure).
- android.ext.shared was skipped, but renamed provider com.miui.ext.shared.helper was scanned;
  no more "Missing required shared library:android.ext.shared".
- Only fatal left: Signature|privileged permissions not in privapp-permissions allowlist for
  com.google.android.gms (/product/priv-app/GmsCore):
  INSTALL_LOCATION_PROVIDER, PACKET_KEEPALIVE_OFFLOAD, LOG_COMPAT_CHANGE,
  READ_COMPAT_CHANGE_CONFIG, SATELLITE_COMMUNICATION.
Added exactly those five to the GMS entry in both product allowlist copies.

Kept from v5:
- No global spoof; ro.product.mod_device stays sunstone.
- ExtSharedHelper.apk = MIUI's ExtShared with package renamed to com.miui.ext.shared.helper,
  still declaring library android.ext.shared; original APK signing block preserved.
- GmsCore 26.50.31, Phonesky 54.2.12-31 clean from phone data apps.
- GSF 14 patched androidx -> androidX, Google cert/signing block preserved.
- Module's system tree must be SELinux-labeled u:object_r:system_file:s0.
- Boot guard: post-fs-data.sh disables module for next boot if a second attempt starts;
  service.sh clears count after boot_completed.
- HtmlViewer untouched; no bind mounts.
