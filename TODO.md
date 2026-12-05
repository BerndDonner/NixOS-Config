# Technical Debt and Temporary Configuration

Temporary configuration should have a reason, removal criteria and a cleanup plan.
Review this file when updating nixpkgs or revisiting the affected host.

## kitty: Temporary kernel pin

- Introduced: 2026-12-01.
- Reason: Hibernate/resume issues with MediaTek MT7925e (IOMMU IO_PAGE_FAULT,
  firmware command timeout and wiphy_resume returning -110).
- Baseline: BIOS 4.02, Linux 7.2.4. Hibernate itself succeeds without
  the old workarounds, but the native Wi-Fi resume reports kernel warnings.
- Temporary solution: Use `pkgs.unstable.linuxPackages_7_3`
  (Linux 7.3.6 at the current pin).
- Initial target: Linux 7.4-rc5 (verified in nixpkgs revision
  `7687e73ff4391c39d61e37f5628756e47bfb0cdf` on 2026-11-30).
  Includes the EFI/TPM hibernation fix and newer MediaTek driver code;
  a fix for kitty's exact Wi-Fi failure is not yet demonstrated.

### Test results (2026-12-01)

- Linux 7.4-rc5: two successful image restores in the default ACPI S4
  (platform) mode, with and without an attached Arduino. The previous
  MT7925e IOMMU faults, firmware command timeout and wiphy_resume -110
  warnings did not recur in either cycle. However, kitty immediately
  powered back on in both tests.
- New boot-time GPIO error: gpio-keys could not claim IRQ 136 (power),
  returning -ETIMEDOUT from amd_gpio_irq_set_type().
- Suspect regression: Linux commit
  [44c232e80adc](https://github.com/torvalds/linux/commit/44c232e80adc26634e40b3dbeaa20711da9ecf0d)
  ("pinctrl: amd: add timeout to irq-enable readback") introduced a 1 ms
  timeout. A proposed correction increases it to 1 s. The causal link
  between this GPIO error and immediate S4 wakeup is not established.
- Another relevant GPIO change is
  [1cca81a683da](https://github.com/torvalds/linux/commit/1cca81a683da7f0ef2fbaf34442376044cbbad22)
  (clear S4 wake bits when firmware has _AEI).
- Next test: Linux 7.3.6 from the existing locked `nixpkgs-unstable` revision
  `332be32d7d0c4a8958a51915e145e99171b16107`. This version predates the GPIO
  timeout change. Retain the default platform mode and all other settings.
  The same kernel release does not guarantee an identical Nix derivation.

Verify the selected kernel with
`nix eval --raw .#nixosConfigurations.kitty.config.boot.kernelPackages.kernel.version`.
The regular and unstable nixpkgs pins are unchanged. Recheck the selected
kernel after future unstable updates; the 7.3 series will eventually be removed.

### Removal criteria

- Regular nixpkgs provides a kernel containing the relevant EFI/TPM and
  MT7925e resume fixes.
- Hibernate works reliably with that kernel, including Wi-Fi resume
  without IOMMU faults, timeouts or kernel WARN traces.

### Cleanup

- [ ] Restore `pkgs.linuxPackages_latest` in kitty once the regular kernel is suitable.
- [ ] Verify hibernation without workarounds.
- [ ] Remove this TODO entry once the cleanup is complete.

## DevShell API: redundant `inputs` parameter in update checks

- Identified: 2026-12-05 while adapting tabby-bootstrap to the shared
  `mkPythonDevShell` API.
- Confirmed: `lib/python-develop.nix` forwards `inputs`, `flakeLockPath`
  and `checkInputs` to `lib/devshell-update.nix`. The latter requires
  non-null `inputs` whenever `checkInputs` is non-empty, but never reads
  its contents or forwards it to `lib/update-warning-hook.nix`.
- The actual check reads the consumer's `flake.lock` and uses
  `checkInputs` to select nodes, deriving the GitHub repository, ref
  and pinned revision from the lock file. Thus the evaluated flake
  input set is not needed by the current update-check implementation.
- Consumers such as tabby-bootstrap must currently pass both
  `inputs = { inherit nixos-config; };` and
  `flakeLockPath = ./flake.lock;`, although only the latter supplies
  data to the check.

### Cleanup

- [ ] Audit all shared DevShell constructors, other uses of `inputs`,
  documentation, templates and downstream consumers before changing the API.
- [ ] Remove the redundant non-null check in `lib/devshell-update.nix`
  and stop forwarding `inputs` solely for update checks. Retain any
  independent uses discovered in the audit.
- [ ] Coordinate compatibility: consider accepting the obsolete argument
  temporarily in public constructors so existing consumers do not fail
  with an unexpected argument after updating their NixOS-Config pin.
  Remove it once consumers have migrated.
- [ ] Keep `flakeLockPath` required when `checkInputs` is non-empty;
  preserve `checkInputs = [ ]` as the opt-out and existing cached,
  non-blocking, informational behavior.
- [ ] Verify evaluation without `inputs`, missing-lock-path validation,
  opt-out without a lock path, and normal shell entry/update warnings.
  Test representative downstream shells (including tabby-bootstrap's
  ollama and tabby shells) against the updated pin.
- [ ] Remove this TODO entry once the API and consumers are cleaned up.
