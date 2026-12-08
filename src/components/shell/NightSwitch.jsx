import { useLocation, useNavigate } from 'react-router-dom';

// Night Cravings is a section of its own. The switch takes you there and back; the address is its state.
export default function NightSwitch() {
  const navigate = useNavigate();
  const on = useLocation().pathname === '/night';
  return (
    <button type="button" role="switch" aria-checked={on} aria-label="Night cravings" className="ix-switch" onClick={() => navigate(on ? '/' : '/night')}>
      <span className="ix-switch-track" aria-hidden="true"><span className="ix-switch-thumb" /></span>
      <span className="ix-switch-label" aria-hidden="true"><span className="ix-switch-label-short">Night</span><span className="ix-switch-label-long">Night cravings</span></span>
    </button>
  );
}
