# Technical Debt and Temporary Configuration

Temporary configuration should have a reason, removal criteria and a cleanup plan.
Review this file when updating nixpkgs or revisiting the affected host.

## kitty: Temporary kernel pin

- Introduced: 2026-12-01.
- Reason: Hibernate/resume issues with MediaTek MT7925e (IOMMU IO_PAGE_FAULT,
  firmware command timeout and wiphy_resume returning -110).
- Baseline: BIOS 4.02, Linux 7.2.4. Hibernate itself succeeds without
  the old workarounds, but the native Wi-Fi resume reports kernel warnings.
- Temporary solution: Independent `nixpkgs-kitty-kernel` input using
  `linuxPackages_latest` only for kitty.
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
- Next test: Linux 7.3.6 via linuxPackages_latest from the same locked
  nixpkgs-kitty-kernel revision. This version predates the GPIO timeout
  change. Retain the default platform mode and all other settings.

Initialize/update only this input with
`nix flake update nixpkgs-kitty-kernel`, then verify the selected kernel with
`nix eval --raw .#nixosConfigurations.kitty.config.boot.kernelPackages.kernel.version`.
Keep the existing regular and unstable nixpkgs pins unchanged for the test.

### Removal criteria

- Regular nixpkgs provides a kernel containing the relevant EFI/TPM and
  MT7925e resume fixes.
- Hibernate works reliably with that kernel, including Wi-Fi resume
  without IOMMU faults, timeouts or kernel WARN traces.

### Cleanup

- [ ] Restore `pkgs.linuxPackages_latest` and the `pkgs` module argument in kitty.
- [ ] Remove `kittyKernelPackages` from kitty's `specialArgs`.
- [ ] Remove `nixpkgs-kitty-kernel` from `flake.nix`.
- [ ] Regenerate `flake.lock` to remove the corresponding entry without updating
      unrelated inputs.
- [ ] Verify hibernation without workarounds.
- [ ] Remove this TODO entry once the cleanup is complete.
