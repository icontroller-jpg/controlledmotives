import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Route, Routes } from 'react-router-dom';

import '@fontsource/cormorant-garamond/400.css';
import '@fontsource/cormorant-garamond/500.css';
import '@fontsource/cormorant-garamond/400-italic.css';
import '@fontsource/dm-sans/400.css';
import '@fontsource/dm-sans/500.css';
import './desk.css';

import ClientRoom from './ClientRoom.jsx';
import DeskApp from './DeskApp.jsx';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/room" element={<ClientRoom />} />
        <Route path="/desk/*" element={<DeskApp />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);