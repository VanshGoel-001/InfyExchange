import { Link } from 'react-router-dom';
import logoSvg from '../../assets/InfyExchange-logo-v2.svg';

export default function Footer() {
  return (
    <div className="ix-footer" role="contentinfo">
      <div className="ix-footer-in">
        <span className="ix-footer-brand">
          <img src={logoSvg} alt="" width="20" height="20" />
          InfyExchange, for Infosys Mysore trainees
        </span>
        <nav aria-label="Footer">
          <Link to="/listings">Browse</Link>
          <Link to="/needs">Requests</Link>
          <a href="/privacy.html">Privacy</a>
        </nav>
      </div>
    </div>
  );
}
