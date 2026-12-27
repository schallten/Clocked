import type { EmscriptenModule, EmscriptenOptions } from "./emscripten";

declare function initIvlpp(
  options?: EmscriptenOptions,
): Promise<EmscriptenModule>;
export default initIvlpp;
