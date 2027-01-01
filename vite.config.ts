import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import {fileURLToPath} from 'node:url';
export default defineConfig({plugins:[react()],build:{rollupOptions:{input:{index:fileURLToPath(new URL('./index.html',import.meta.url)),draft:fileURLToPath(new URL('./draft.html',import.meta.url))},output:{entryFileNames:chunk=>chunk.name==='index'?'assets/app.js':'assets/draft-[hash].js'}}},server:{proxy:{'/api':'http://localhost:8000','/draft':'http://localhost:8000'}}});
