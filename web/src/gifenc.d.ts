declare module "gifenc" {
  export function quantize(rgba: Uint8ClampedArray, colors: number): number[][];
  export function applyPalette(
    rgba: Uint8ClampedArray,
    palette: number[][],
  ): Uint8Array;
  export function GIFEncoder(): {
    writeFrame(
      pixels: Uint8Array,
      width: number,
      height: number,
      opts: { palette: number[][]; delay: number; repeat: number },
    ): void;
    finish(): void;
    bytes(): Uint8Array<ArrayBuffer>;
  };
}
