import 'vite/client';

declare global {
  interface ImportMetaEnv { readonly VITE_API_TARGET?: string }
  interface ImportMeta { readonly env: ImportMetaEnv }
}
