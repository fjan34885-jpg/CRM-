import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import WorkforceApp from './WorkforceApp.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <WorkforceApp />
  </StrictMode>,
)
