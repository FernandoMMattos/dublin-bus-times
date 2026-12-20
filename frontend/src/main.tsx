import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "./index.css"
import App from "./App.tsx"

// Older versions kept the Shortcut key here to sign in. Passkeys replaced
// it, so don't leave it lying around in the browser.
localStorage.removeItem("bus-alarm-token")

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
