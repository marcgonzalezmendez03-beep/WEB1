import {createRoot} from 'react-dom/client';
import {DraftSection} from './DraftSection';
import {IntosAdmin} from './ClubEconomy';
const draft=document.getElementById('club-admin-draft');
const coins=document.getElementById('club-admin-intos');
if(draft)createRoot(draft).render(<DraftSection admin/>);
if(coins)createRoot(coins).render(<IntosAdmin/>);
