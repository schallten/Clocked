import type { EmscriptenModule, EmscriptenOptions } from "./emscripten";

declare function initVvp(options?: EmscriptenOptions): Promise<EmscriptenModule>;
export default initVvp;
