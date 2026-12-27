// Minimal types for the Emscripten-generated modules in this folder.
// We only use the in-memory file system and `callMain`.

export interface EmscriptenFS {
  writeFile(path: string, data: string | Uint8Array): void;
  readFile(path: string): Uint8Array;
  readFile(path: string, options: { encoding: "utf8" }): string;
}

export interface EmscriptenModule {
  FS: EmscriptenFS;
  callMain(args: string[]): void;
}

export interface EmscriptenOptions {
  print?: (text: string) => void;
  printErr?: (text: string) => void;
  locateFile?: (path: string) => string;
}
