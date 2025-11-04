import { useState } from 'react';
import axios from 'axios';
import { API } from '../App';
import { generateKeyPair } from '../utils/crypto';
import { Phone, User, Lock, Key } from 'lucide-react';

const AuthPage = ({ onLogin }) => {
  const [step, setStep] = useState('phone'); // 'phone', 'verify', 'register'
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [username, setUsername] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [mockCode, setMockCode] = useState('');

  const handleSendCode = async () => {
    if (!phone || phone.length < 10) {
      setError('Please enter a valid phone number');
      return;
    }

    setLoading(true);
    setError('');

    try {
      const response = await axios.post(`${API}/auth/send-code`, { phone });
      // Extract mock code from response
      const match = response.data.message.match(/Mock: (\d{6})/);
      if (match) {
        setMockCode(match[1]);
      }
      setStep('verify');
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to send code');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyCode = async () => {
    if (!code || code.length !== 6) {
      setError('Please enter the 6-digit code');
      return;
    }

    setLoading(true);
    setError('');

    try {
      const response = await axios.post(`${API}/auth/verify-code`, { phone, code });

      if (response.data.user_exists) {
        const user = response.data.user;
        const keys = await generateKeyPair();
        onLogin(user, keys.privateKey);
      } else {
        setStep('register');
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Verification failed');
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async () => {
    if (!username || username.length < 2) {
      setError('Please enter a username');
      return;
    }

    setLoading(true);
    setError('');

    try {
      const keys = await generateKeyPair();

      const response = await axios.post(`${API}/auth/register`, {
        phone,
        username,
        public_key: keys.publicKey,
      });

      onLogin(response.data, keys.privateKey);
    } catch (err) {
      setError(err.response?.data?.detail || 'Registration failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <div className="w-full max-w-md animate-fade-in">
        {/* Logo/Header */}
        <div className="text-center mb-8">
          <div className="inline-block p-4 rounded-full glass mb-4">
            <Lock className="w-12 h-12 text-white" />
          </div>
          <h1 className="text-5xl font-bold text-white mb-2">Whispr</h1>
          <p className="text-white/80 text-lg">Your secrets, your way</p>
        </div>

        {/* Auth Card */}
        <div className="card">
          {step === 'phone' && (
            <div className="space-y-6">
              <div>
                <h2 className="text-2xl font-bold text-white mb-2">Welcome</h2>
                <p className="text-white/70">Enter your phone number to continue</p>
              </div>

              <div className="space-y-4">
                <div className="relative">
                  <Phone className="absolute left-4 top-1/2 transform -translate-y-1/2 w-5 h-5 text-white/50" />
                  <input
                    type="tel"
                    placeholder="Phone number"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="input-field pl-12"
                    data-testid="phone-input"
                  />
                </div>

                <button
                  onClick={handleSendCode}
                  disabled={loading}
                  className="btn-primary w-full"
                >
                  {loading ? 'Sending...' : 'Send Code'}
                </button>

                {error && <p className="text-red-400 text-sm">{error}</p>}
                {mockCode && (
                  <p className="text-green-400 text-sm">
                    Mock code (for testing): {mockCode}
                  </p>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default AuthPage;
