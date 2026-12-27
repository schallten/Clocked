import type { EmscriptenModule, EmscriptenOptions } from "./emscripten";

declare function initIvl(options?: EmscriptenOptions): Promise<EmscriptenModule>;
export default initIvl;
