import {createContext,useContext,useEffect,useState} from 'react';
import {api,toFailure} from '../services/api'; import {failureCopy} from '../utils/messages';
const AuthContext=createContext(null);
// Set while someone is deliberately logging out, so the page they are leaving does not send them to the login screen on its way out.
export const leaving={on:false};
export function AuthProvider({children}){const [token,setToken]=useState(()=>localStorage.getItem('infy_token')), [user,setUser]=useState(null),[loading,setLoading]=useState(true),[authError,setAuthError]=useState(''),[attempt,setAttempt]=useState(0);
useEffect(()=>{
  const handleAuthExpired=()=>{try{sessionStorage.setItem('infy_expired','1')}catch{}setToken(null);setUser(null)};
  // Another tab logged out (or in as someone else): follow it, so this tab stops showing the old account.
  const handleStorage=e=>{if(e.key!=='infy_token'&&e.key!==null)return;const next=localStorage.getItem('infy_token');setToken(next);if(!next)setUser(null)};
  window.addEventListener('auth:expired',handleAuthExpired);
  window.addEventListener('storage',handleStorage);
  return ()=>{window.removeEventListener('auth:expired',handleAuthExpired);window.removeEventListener('storage',handleStorage)};
},[]);
useEffect(()=>{if(!token){setLoading(false);return;} setAuthError('');api.me(token).then(setUser).catch(e=>{/* Only a 401 means the token is bad. A network blip or a 5xx must not log anyone out: keep the token and offer a retry. */if(e.status===401){localStorage.removeItem('infy_token');setToken(null)}else setAuthError(failureCopy(toFailure(e),'generic').text)}).finally(()=>setLoading(false))},[token,attempt]); const login=async credentials=>{const data=await api.login(credentials);localStorage.setItem('infy_token',data.access_token);setToken(data.access_token);const profile=await api.me(data.access_token);setUser(profile);return profile}; const loginWithGoogle=async credential=>{const data=await api.googleLogin(credential);localStorage.setItem('infy_token',data.access_token);setToken(data.access_token);const profile=await api.me(data.access_token);setUser(profile);return profile}; const retryAuth=()=>{setLoading(true);setAttempt(a=>a+1)}; const logout=()=>{leaving.on=true;setTimeout(()=>{leaving.on=false},1500);localStorage.removeItem('infy_token');setToken(null);setUser(null)}; /* A password change answers with a fresh token: older ones stop working. */ const replaceToken=t=>{localStorage.setItem('infy_token',t);setToken(t)}; const refreshUser=async()=>{const profile=await api.me(token);setUser(profile);return profile}; return <AuthContext.Provider value={{token,user,loading,authError,retryAuth,login,loginWithGoogle,logout,setUser,replaceToken,refreshUser}}>{children}</AuthContext.Provider>;}
export const useAuth=()=>useContext(AuthContext);
