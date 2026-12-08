import { Link } from 'react-router-dom';
import { usePopover } from '../../hooks/usePopover';
import { Button, Icon } from '../ui/index.js';

// "Post" asks which of the two things you want to post. Used in the top bar (button) and the phone tab bar (raised button).
export function PostLinks({ onNavigate }) {
  return (
    <>
      <Link to="/listings/new" onClick={onNavigate}>
        <Icon name="tag" />
        <span>Post a listing<small>Sell, rent, lend or give away</small></span>
      </Link>
      <Link to="/needs/new" onClick={onNavigate}>
        <Icon name="megaphone" />
        <span>Post a request<small>Ask for something you need</small></span>
      </Link>
    </>
  );
}

export default function PostMenu() {
  const { open, setOpen, close, box, trigger } = usePopover();
  return (
    <div className="ix-menu-wrap ix-post" ref={box}>
      <Button ref={trigger} icon="plus" aria-expanded={open} aria-haspopup="true" onClick={() => setOpen((v) => !v)}>Post</Button>
      {open && <div className="ix-menu ix-menu-post" role="group" aria-label="Post"><PostLinks onNavigate={close} /></div>}
    </div>
  );
}
