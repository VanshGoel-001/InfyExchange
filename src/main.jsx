import {createRoot} from 'react-dom/client';
import App from './app/App';
import './style.css';
import './styles/tokens.css';
import './styles/night-theme.css';
import './styles/base.css';
import './styles/ui.css';
import './styles/shell.css';
import './styles/browse.css';
import './styles/pages.css';
import './styles/night.css';

createRoot(document.getElementById('root')).render(<App/>);
