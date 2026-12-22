# Preserve the public pygame-avx2 name for consuming project flakes.
# pygame-ce's Meson build enables AVX2 code on x86 when the compiler supports
# it, with runtime SIMD dispatch. Use nixpkgs' complete upstream package
# instead of re-running its configure phase or forcing global AVX2/FMA flags.
final: prev: {
  pythonPackagesExtensions =
    prev.pythonPackagesExtensions
    ++ [
      (_pyfinal: pyprev: {
        pygame-avx2 = pyprev.pygame-ce;
      })
    ];
}
