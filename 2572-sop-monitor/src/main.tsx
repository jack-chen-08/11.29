import React from 'react';
import ReactDOM from 'react-dom/client';
import 'tdesign-react/es/style/index.css';
import './index.css';
import { SopMonitor } from './pages/SopMonitor';

ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <React.StrictMode>
    <SopMonitor />
  </React.StrictMode>,
);
