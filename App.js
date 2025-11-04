import { useState, useEffect } from 'react';
import '@/App.css';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import AuthPage from './pages/AuthPage';
import MainPage from './pages/MainPage';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

function App() {
  const [currentUser, setCurrentUser] = useState(null);
  const [privateKey, setPrivateKey] = useState(null);

  useEffect(() => {
    // Check if user is logged in
    const savedUser = localStorage.getItem('currentUser');
    const savedPrivateKey = localStorage.getItem('privateKey');
    
    if (savedUser && savedPrivateKey) {
      setCurrentUser(JSON.parse(savedUser));
      setPrivateKey(savedPrivateKey);
    }
  }, []);

  const handleLogin = (user, privKey) => {
    setCurrentUser(user);
    setPrivateKey(privKey);
    localStorage.setItem('currentUser', JSON.stringify(user));
    localStorage.setItem('privateKey', privKey);
  };

  const handleLogout = () => {
    setCurrentUser(null);
    setPrivateKey(null);
    localStorage.removeItem('currentUser');
    localStorage.removeItem('privateKey');
  };

  return (
    <div className="App">
      <BrowserRouter>
        <Routes>
          <Route 
            path="/auth" 
            element={
              currentUser ? 
                <Navigate to="/" replace /> : 
                <AuthPage onLogin={handleLogin} />
            } 
          />
          <Route 
            path="/*" 
            element={
              currentUser ? 
                <MainPage 
                  currentUser={currentUser} 
                  privateKey={privateKey} 
                  onLogout={handleLogout}
                /> : 
                <Navigate to="/auth" replace />
            } 
          />
        </Routes>
      </BrowserRouter>
    </div>
  );
}

export default App;

