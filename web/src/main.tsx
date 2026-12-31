import '@fontsource-variable/red-hat-mono/index.css'
import '@fontsource-variable/schibsted-grotesk/index.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
