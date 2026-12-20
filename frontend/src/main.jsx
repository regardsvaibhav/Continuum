import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './styles.css'
import Workspace from './Workspace'
import './workspace.css'
import './console.css'

const legacy = import.meta.env.DEV && new URLSearchParams(location.search).has('legacy')
createRoot(document.getElementById('root')).render(legacy ? <App /> : <Workspace />)
