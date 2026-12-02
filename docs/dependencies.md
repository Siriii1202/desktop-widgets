# Dependency review

See [THIRD_PARTY_NOTICES](../THIRD_PARTY_NOTICES.md) for the runtime inventory,
license choices and distribution scope; original notices are in [licenses](licenses).
The authoritative dependency versions and hashes are in `uv.lock`.

OAuth/MSAL has been removed; calendar access uses a read-only ICS subscription.
