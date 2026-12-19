# Production Release Checklist

A checked item must reference evidence for the exact candidate commit and artifact. Do not check an item because its code path or test fixture exists.

- [ ] Project SPDX license selected; legal review approved; license and third-party notices hashes recorded.
- [ ] Production dependency lock committed with exact versions and SHA-256 hashes for all direct/transitive and build dependencies.
- [ ] Dependency vulnerability scan passed; exceptions documented and approved.
- [ ] Threat model reviewed; security verification complete; findings dispositioned.
- [ ] CycloneDX or SPDX SBOM generated from the exact locked environment and hash-verified.
- [ ] Container base image pinned by digest; runtime non-root; image digest recorded.
- [ ] Container signature verified; build provenance retained.
- [ ] Every production model card independently reviewed and hash-verified.
- [ ] Every production dataset card independently reviewed and hash-verified; rights and restrictions resolved.
- [ ] Phase 12 target-device profile, numerical parity and performance report accepted on the actual device.
- [ ] Phase 15 field pilot authorized, executed, independently measured, reviewed and signed off.
- [ ] TLS, external secrets, role access, backup/restore, health check, incident response and retention approved.
- [ ] Technical, security and operations owners have signed the exact candidate.
- [ ] Release validator reports READY_FOR_RELEASE for the exact manifest and repository commit.
- [ ] Artifact is signed and published without changing the source, configuration, lock or evidence after validation.
