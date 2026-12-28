# Contact origin migration

This change covers POST and OPTIONS at /api/contact only. It accepts the legacy apex and the new apex and www over HTTPS. For the new origins the verification response must report the matching hostname. Keep the existing secret and site key pairing. Check the widget owner and allowed domains before enabling the form. Keep the legacy navigation bridge until preflight and a controlled submission both succeed.

The deployed production Worker has an untagged source history. The QR branch, portal admin implementation and bridge SQL on disk diverge from GitHub main. Apply the reviewed contact change to the reconciled production source before release. Local focused tests passed with simulated Turnstile and mail. The committed bridge suite expects staff_control, which is absent from the committed fixture migrations. Remote schema and checkout operations are outside the contact change. See the private infrastructure release record for handoff.
