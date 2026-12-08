import { Link } from 'react-router-dom';
import logoSvg from '../../assets/InfyExchange-logo-v2.svg';

export default function Logo() {
  return (
    <Link to="/" className="ix-logo" aria-label="InfyExchange home">
      <img src={logoSvg} alt="" width="36" height="36" />
      <span>InfyExchange</span>
    </Link>
  );
}
