import { useCallback, useEffect, useMemo, useState } from 'react'
import { ArrowDownRight, ArrowRight, CalendarDays, Check, ChevronDown, CircleUserRound, Compass, MapPin, Minus, Plus, Search, ShieldCheck, Sparkles, Ticket, X } from 'lucide-react'
import { dateParts, money, request } from './api'

const categories = ['All events', 'Music', 'Arts & culture', 'Food & drink', 'Community', 'Sports']
const categoryMap = { Music: 'concert', 'Arts & culture': 'theatre', 'Food & drink': 'food', Community: 'conference', Sports: 'sports' }

function App() {
  const [events, setEvents] = useState([])
  const [bookings, setBookings] = useState([])
  const [user, setUser] = useState(() => JSON.parse(localStorage.getItem('gatheround-user') || 'null'))
  const [token, setToken] = useState(() => localStorage.getItem('gatheround-token'))
  const [view, setView] = useState('discover')
  const [category, setCategory] = useState('All events')
  const [query, setQuery] = useState('')
  const [authMode, setAuthMode] = useState('')
  const [notice, setNotice] = useState(null)
  const [loading, setLoading] = useState(true)
  const [bookingEvent, setBookingEvent] = useState(null)
  const [adminOpen, setAdminOpen] = useState(false)

  const loadEvents = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (query.trim()) params.set('q', query.trim())
      if (categoryMap[category]) params.set('category', categoryMap[category])
      const path = params.size ? `/api/events/search?${params}` : '/api/events'
      setEvents(await request(path))
    } catch (error) { setNotice({ kind: 'error', text: error.message }) }
    finally { setLoading(false) }
  }, [query, category])

  const loadBookings = useCallback(async () => {
    if (!token) return setBookings([])
    try { setBookings(await request('/api/bookings/me', { token })) }
    catch (error) { if (error.message.includes('token')) logout(); else setNotice({ kind: 'error', text: error.message }) }
  }, [token])

  useEffect(() => { const timer = setTimeout(loadEvents, 220); return () => clearTimeout(timer) }, [loadEvents])
  useEffect(() => { loadBookings() }, [loadBookings])

  function logout() {
    localStorage.removeItem('gatheround-token'); localStorage.removeItem('gatheround-user')
    setToken(null); setUser(null); setView('discover'); setBookings([])
  }

  async function cancelBooking(booking) {
    try { await request(`/api/bookings/${booking.id}/cancel`, { method: 'POST', token }); setNotice({ kind: 'success', text: 'Your tickets are back in the crowd.' }); await Promise.all([loadBookings(), loadEvents()]) }
    catch (error) { setNotice({ kind: 'error', text: error.message }) }
  }

  async function reserve(event, tickets) {
    if (!token) { setBookingEvent(null); setAuthMode('login'); return }
    try {
      const order = await request(`/api/events/${event.id}/orders`, { method: 'POST', token, body: JSON.stringify({ tickets }) })
      if (!window.Razorpay) throw new Error('Secure checkout did not load. Please refresh and try again.')
      const checkout = new window.Razorpay({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency,
        name: 'Gatheround',
        description: `${tickets} ticket${tickets === 1 ? '' : 's'} · ${event.name}`,
        order_id: order.order_id,
        prefill: { name: user?.name, email: user?.email },
        theme: { color: '#b5f05f' },
        modal: { ondismiss: () => { Promise.all([loadBookings(), loadEvents()]); setNotice({ kind: 'error', text: 'Payment was not completed. Your seat hold will expire in 15 minutes.' }) } },
        handler: async response => {
          try {
            await request('/api/payments/verify', { method: 'POST', token, body: JSON.stringify({ booking_id: order.booking_id, razorpay_order_id: response.razorpay_order_id, razorpay_payment_id: response.razorpay_payment_id, razorpay_signature: response.razorpay_signature }) })
            setNotice({ kind: 'success', text: 'Payment confirmed. Your tickets are ready.' })
          } catch (error) { setNotice({ kind: 'error', text: `${error.message} If your payment was debited, check My tickets before retrying.` }) }
          finally { setBookingEvent(null); await Promise.all([loadBookings(), loadEvents()]) }
        },
      })
      checkout.on('payment.failed', () => setNotice({ kind: 'error', text: 'Payment could not be completed. Your seat hold will expire in 15 minutes.' }))
      setBookingEvent(null)
      checkout.open()
      await loadEvents()
    }
    catch (error) { setNotice({ kind: 'error', text: error.message }) }
  }

  async function createEvent(payload) {
    try { await request('/api/events', { method: 'POST', token, body: JSON.stringify(payload) }); setAdminOpen(false); setNotice({ kind: 'success', text: 'Event is live. Let the good times begin.' }); await loadEvents() }
    catch (error) { setNotice({ kind: 'error', text: error.message }) }
  }

  async function updateEvent(id, payload) {
    try { await request(`/api/events/${id}`, { method: 'PUT', token, body: JSON.stringify(payload) }); setNotice({ kind: 'success', text: 'Event details updated.' }); await loadEvents(); return true }
    catch (error) { setNotice({ kind: 'error', text: error.message }); return false }
  }

  async function deleteEvent(id) {
    try { await request(`/api/events/${id}`, { method: 'DELETE', token }); setNotice({ kind: 'success', text: 'Event removed.' }); await loadEvents(); return true }
    catch (error) { setNotice({ kind: 'error', text: error.message }); return false }
  }

  async function addSeats(id, seats) {
    try { await request(`/api/events/${id}/add-seats`, { method: 'POST', token, body: JSON.stringify({ seats }) }); setNotice({ kind: 'success', text: 'More spots are open.' }); await loadEvents(); return true }
    catch (error) { setNotice({ kind: 'error', text: error.message }); return false }
  }

  const isMyBookings = view === 'bookings'
  const visibleBookings = useMemo(() => bookings, [bookings])

  return <div className="app-shell">
    <div className="topline"><span>GOOD THINGS HAPPEN WHEN WE GATHER.</span><span>CURATED FOR YOUR CITY <ArrowDownRight size={12} /></span></div>
    <header className="site-header">
      <a className="brand" href="#top" onClick={() => setView('discover')} aria-label="Gatheround home"><span className="brand-mark"><span /></span><span>gather<span className="brand-light">ound</span></span></a>
      <nav className="desktop-nav" aria-label="Main navigation"><button className={!isMyBookings ? 'nav-link active' : 'nav-link'} onClick={() => setView('discover')}>Discover</button><button className={isMyBookings ? 'nav-link active' : 'nav-link'} onClick={() => user ? setView('bookings') : setAuthMode('login')}>My tickets {bookings.length > 0 && <span className="nav-count">{bookings.filter(b => b.status === 'confirmed').length}</span>}</button></nav>
      <div className="header-actions">{user?.is_admin && <><button className="admin-shortcut manage-shortcut" onClick={() => setAdminOpen('manage')}><CalendarDays size={15} /> Manage</button><button className="admin-shortcut" onClick={() => setAdminOpen('create')}><Plus size={15} /> Add event</button></>}{user ? <div className="user-menu"><CircleUserRound size={18} /><span>{user.name.split(' ')[0]}</span><button aria-label="Log out" className="logout-button" onClick={logout}>Log out</button></div> : <button className="login-button" onClick={() => setAuthMode('login')}>Log in <ArrowRight size={15} /></button>}</div>
    </header>

    {isMyBookings ? <main className="bookings-page page-width"><div className="eyebrow"><Ticket size={14} /> YOUR PLANS, ALL IN ONE PLACE</div><h1 className="page-heading">The good stuff<br /><em>you’ve booked.</em></h1><p className="page-intro">Every ticket is a little promise to your future self.</p>
      {!user ? <EmptyState icon={<Ticket />} title="Your tickets live here." body="Log in to pick up where the good times left off." action="Log in" onClick={() => setAuthMode('login')} /> : visibleBookings.length === 0 ? <EmptyState icon={<Compass />} title="Nothing on the calendar. Yet." body="Your next favorite memory is only a few clicks away." action="Explore events" onClick={() => setView('discover')} /> : <div className="booking-list">{visibleBookings.map(booking => <BookingRow key={booking.id} booking={booking} onCancel={() => cancelBooking(booking)} />)}</div>}</main> : <>
      <main id="top">
        <section className="hero page-width"><div className="hero-copy"><div className="eyebrow"><Sparkles size={14} /> A LITTLE MORE LIFE, TOGETHER</div><h1>Make plans.<br /><em>Make memories.</em></h1><p>The best nights don’t happen by accident. Find the ones worth showing up for.</p><a className="hero-link" href="#events">Find your next thing <ArrowDownRight size={16} /></a><div className="hero-note"><span className="note-rule" /> GOOD COMPANY IS ALWAYS IN SEASON</div></div><div className="hero-art" aria-label="A lively crowd at a night out"><div className="art-orbit orbit-one" /><div className="art-orbit orbit-two" /><div className="art-sun" /><div className="art-disc disc-one" /><div className="art-disc disc-two" /><div className="art-disc disc-three" /><div className="art-caption"><span>01 / ALWAYS A GOOD IDEA</span><strong>Go where<br />the night goes.</strong><ArrowDownRight size={22} /></div><div className="art-side-note">MAKE ROOM FOR THE UNEXPECTED</div></div><div className="hero-index">G / 01</div></section>
        <section className="event-section page-width" id="events"><div className="section-head"><div><div className="eyebrow"><span className="live-dot" /> THE CITY IS CALLING</div><h2>Find your <em>kind of fun.</em></h2></div><a className="view-all" href="#events">GOOD THINGS AHEAD <ArrowRight size={15} /></a></div>
          <div className="event-tools"><div className="filter-tabs" role="tablist" aria-label="Filter by event type">{categories.map(item => <button key={item} role="tab" aria-selected={category === item} className={category === item ? 'filter-tab selected' : 'filter-tab'} onClick={() => setCategory(item)}>{item}</button>)}</div><label className="search-box"><Search size={17} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Find an event, venue, feeling…" aria-label="Search events" /><span className="search-shortcut">⌘ K</span></label></div>
          {loading ? <div className="loading-state"><span className="loader" /> Finding your next good time…</div> : events.length === 0 ? <EmptyState icon={<CalendarDays />} title="It’s quiet around here." body={query || category !== 'All events' ? 'Try a different search or filter. The good stuff is out there.' : 'New plans are finding their way here. Check back soon.'} action={query || category !== 'All events' ? 'Clear filters' : undefined} onClick={() => { setQuery(''); setCategory('All events') }} /> : <div className="event-grid">{events.map((event, index) => <EventCard key={event.id} event={event} index={index} onBook={() => setBookingEvent(event)} />)}</div>}
        </section>
        <section className="manifesto page-width"><div className="manifesto-left"><div className="eyebrow">A NOTE TO YOUR FUTURE SELF</div><h2>One day you’ll be glad<br />you <em>said yes.</em></h2></div><div className="manifesto-right"><p>To the stranger who becomes a friend. To the song you’ll still be humming next week. To a Tuesday that turns into a story.</p><span>THAT’S WHAT WE’RE HERE FOR. <Sparkles size={13} /></span></div></section>
      </main>
    </>}
    <footer className="site-footer page-width"><a className="brand footer-brand" href="#top"><span className="brand-mark"><span /></span><span>gather<span className="brand-light">ound</span></span></a><span>MADE FOR THE MOMENTS THAT STAY WITH YOU.</span><span>© 2026 GATHEROUND</span></footer>
    {notice && <div className={`toast ${notice.kind}`} role="status"><span className="toast-mark">{notice.kind === 'success' ? <Check size={16} /> : <X size={16} />}</span>{notice.text}<button onClick={() => setNotice(null)} aria-label="Dismiss"><X size={15} /></button></div>}
    {authMode && <AuthModal mode={authMode} setMode={setAuthMode} onClose={() => setAuthMode('')} onSuccess={result => { setToken(result.access_token); setUser(result.user); localStorage.setItem('gatheround-token', result.access_token); localStorage.setItem('gatheround-user', JSON.stringify(result.user)); setAuthMode(''); setNotice({ kind: 'success', text: `Welcome in, ${result.user.name.split(' ')[0]}.` }) }} />}
    {bookingEvent && <BookingModal event={bookingEvent} onClose={() => setBookingEvent(null)} onConfirm={reserve} user={user} />}
    {adminOpen && <AdminModal initialView={adminOpen} events={events} token={token} onClose={() => setAdminOpen(false)} onCreate={createEvent} onUpdate={updateEvent} onDelete={deleteEvent} onAddSeats={addSeats} />}
  </div>
}

function EventCard({ event, index, onBook }) {
  const date = dateParts(event.starts_at)
  const disabled = event.seats_available < 1 || new Date(event.starts_at) <= new Date()
  const visual = ['card-art-lime', 'card-art-rose', 'card-art-blue', 'card-art-orange'][index % 4]
  const label = ({ concert: 'LIVE MUSIC', theatre: 'ARTS & CULTURE', conference: 'COMMUNITY', sports: 'SPORTS', food: 'FOOD & DRINK' })[event.category.toLowerCase()] || event.category.toUpperCase()
  return <article className="event-card"><div className={`card-art ${visual}`}><div className="card-art-index">EVENT / {String(index + 1).padStart(2, '0')}</div><div className="card-symbol">{['✳', '◌', '⌘', '✺'][index % 4]}</div><div className="category-chip">{label}</div><div className="date-tile"><strong>{date.day}</strong><span>{date.month}</span></div></div><div className="event-info"><div className="event-time">{date.weekday.toUpperCase()} · {date.time}</div><h3>{event.name}</h3><div className="event-venue"><MapPin size={14} />{event.venue}</div><div className="event-card-bottom"><div><span className="price-label">FROM</span><strong className="event-price">{money(event.price)}</strong></div><button className="card-book" onClick={onBook} disabled={disabled}>{event.seats_available < 1 ? 'Sold out' : disabled ? 'Started' : <>Get tickets <ArrowRight size={14} /></>}</button></div><div className="seats-line"><span className={event.seats_available < 10 ? 'seats-low' : ''}>{event.seats_available} {event.seats_available === 1 ? 'spot' : 'spots'} left</span><span>/{event.code}</span></div></div></article>
}

function BookingRow({ booking, onCancel }) {
  const date = dateParts(booking.event_starts_at)
  const canCancel = booking.status === 'confirmed' && new Date(booking.event_starts_at) > new Date()
  return <article className="booking-row"><div className="booking-date"><strong>{date.day}</strong><span>{date.month}</span></div><div className="booking-main"><div className="event-time">{date.weekday.toUpperCase()} · {date.time}</div><h3>{booking.event_name}</h3><div className="event-venue"><MapPin size={14} />{booking.venue}</div></div><div className="booking-detail"><span>{booking.tickets} {booking.tickets === 1 ? 'ticket' : 'tickets'}</span><strong>{money(booking.total_price)}</strong></div><div className="booking-actions"><span className={`status-pill ${booking.status}`}>{booking.status}</span>{canCancel && <button className="cancel-button" onClick={onCancel}>Cancel booking</button>}</div></article>
}

function EmptyState({ icon, title, body, action, onClick }) { return <div className="empty-state"><div className="empty-icon">{icon}</div><h3>{title}</h3><p>{body}</p>{action && <button className="empty-action" onClick={onClick}>{action} <ArrowRight size={15} /></button>}</div> }

function AuthModal({ mode, setMode, onClose, onSuccess }) {
  const [busy, setBusy] = useState(false); const [error, setError] = useState('')
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError('')
    const form = new FormData(event.currentTarget)
    const isRegister = mode === 'register'
    try { const result = await request(`/api/auth/${isRegister ? 'register' : 'login'}`, { method: 'POST', body: JSON.stringify({ ...(isRegister ? { name: form.get('name') } : {}), email: form.get('email'), password: form.get('password') }) }); onSuccess(result) }
    catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  return <div className="modal-backdrop" onMouseDown={event => event.target === event.currentTarget && onClose()}><div className="modal-card auth-card" role="dialog" aria-modal="true" aria-labelledby="auth-title"><button className="modal-close" onClick={onClose} aria-label="Close"><X /></button><div className="eyebrow"><Sparkles size={14} /> YOUR PEOPLE ARE OUT THERE</div><h2 id="auth-title">{mode === 'register' ? 'Come on in.' : 'Good to have you back.'}</h2><p>{mode === 'register' ? 'A few details, then you’re in the mix.' : 'Pick up right where the fun starts.'}</p><form onSubmit={submit}>{mode === 'register' && <label>Your name<input name="name" required minLength="2" autoComplete="name" placeholder="How should we call you?" /></label>}<label>Email address<input name="email" required type="email" autoComplete="email" placeholder="you@example.com" /></label><label>Password<input name="password" required type="password" minLength="10" autoComplete={mode === 'register' ? 'new-password' : 'current-password'} placeholder="At least 10 characters" /></label>{error && <div className="form-error" role="alert">{error}</div>}<button className="primary-button" disabled={busy}>{busy ? 'One moment…' : mode === 'register' ? 'Create your account' : 'Log in'} <ArrowRight size={16} /></button></form><div className="auth-switch">{mode === 'register' ? 'Already part of the crowd?' : 'New around here?'} <button onClick={() => { setError(''); setMode(mode === 'register' ? 'login' : 'register') }}>{mode === 'register' ? 'Log in' : 'Create an account'}</button></div><div className="secure-note"><ShieldCheck size={14} /> Your account details stay yours.</div></div></div>
}

function BookingModal({ event, onClose, onConfirm, user }) {
  const [count, setCount] = useState(1)
  const date = dateParts(event.starts_at)
  const max = Math.min(event.seats_available, 10)
  return <div className="modal-backdrop" onMouseDown={event => event.target === event.currentTarget && onClose()}><div className="modal-card booking-modal" role="dialog" aria-modal="true" aria-labelledby="book-title"><button className="modal-close" onClick={onClose} aria-label="Close"><X /></button><div className="eyebrow"><Ticket size={14} /> SAVE YOUR SPOT</div><h2 id="book-title">You’re almost <em>there.</em></h2><div className="booking-summary"><div className="booking-date"><strong>{date.day}</strong><span>{date.month}</span></div><div><h3>{event.name}</h3><p>{date.weekday}, {date.time} · {event.venue}</p></div></div><div className="ticket-count"><div><span className="form-label">HOW MANY IN YOUR CREW?</span><span className="count-limit">{event.seats_available} spots still open</span></div><div className="stepper"><button disabled={count <= 1} onClick={() => setCount(n => n - 1)} aria-label="Remove one ticket"><Minus size={15} /></button><span>{count}</span><button disabled={count >= max} onClick={() => setCount(n => n + 1)} aria-label="Add one ticket"><Plus size={15} /></button></div></div><div className="total-line"><span>YOUR TOTAL</span><strong>{money(Number(event.price) * count)}</strong></div><button className="primary-button" onClick={() => onConfirm(event, count)}>{user ? 'Continue to secure payment' : 'Log in to continue'} <ArrowRight size={16} /></button><div className="secure-note"><ShieldCheck size={14} /> {user ? 'Secure Razorpay checkout. Your seats are held for 15 minutes.' : 'Your spot will be reserved after you log in.'}</div></div></div>
}

function AdminModal({ initialView, events, token, onClose, onCreate, onUpdate, onDelete, onAddSeats }) {
  const [screen, setScreen] = useState(initialView)
  const [editing, setEditing] = useState(null)
  const [error, setError] = useState('')
  const [managementEvents, setManagementEvents] = useState(events)
  const [loadingEvents, setLoadingEvents] = useState(false)
  useEffect(() => {
    if (screen !== 'manage') return
    setLoadingEvents(true)
    request('/api/events?limit=250', { token }).then(setManagementEvents).catch(e => setError(e.message)).finally(() => setLoadingEvents(false))
  }, [screen, token, events])
  const date = new Date(Date.now() + 86400000 * 8); date.setMinutes(0, 0, 0)
  const dateDefault = new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
  const eventDefault = editing ? new Date(new Date(editing.starts_at).getTime() - new Date(editing.starts_at).getTimezoneOffset() * 60000).toISOString().slice(0, 16) : dateDefault

  async function submitCreate(event) {
    event.preventDefault(); setError('')
    const form = new FormData(event.currentTarget)
    const payload = { code: form.get('code'), name: form.get('name'), venue: form.get('venue'), category: form.get('category'), starts_at: new Date(form.get('starts_at')).toISOString(), price: Number(form.get('price')).toFixed(2), seats_available: Number(form.get('seats')), description: form.get('description') }
    if (payload.starts_at <= new Date().toISOString()) return setError('Choose a date and time in the future.')
    onCreate(payload)
  }

  async function submitUpdate(event) {
    event.preventDefault(); setError('')
    const form = new FormData(event.currentTarget)
    const payload = { code: form.get('code'), name: form.get('name'), venue: form.get('venue'), category: form.get('category'), starts_at: new Date(form.get('starts_at')).toISOString(), price: Number(form.get('price')).toFixed(2), seats_available: Number(form.get('seats')), description: form.get('description') }
    const saved = await onUpdate(editing.id, payload)
    if (saved) setEditing(null)
  }

  return <div className="modal-backdrop" onMouseDown={event => event.target === event.currentTarget && onClose()}><div className={`modal-card admin-modal ${screen === 'manage' ? 'manage-modal' : ''}`} role="dialog" aria-modal="true" aria-labelledby="admin-title"><button className="modal-close" onClick={onClose} aria-label="Close"><X /></button><div className="eyebrow"><ShieldCheck size={14} /> FOR THE PEOPLE MAKING IT HAPPEN</div><div className="admin-title-row"><div><h2 id="admin-title">{screen === 'manage' ? <>Keep plans <em>in motion.</em></> : <>Bring something <em>to life.</em></>}</h2><p>{screen === 'manage' ? 'Your upcoming events, ready for a little fine-tuning.' : 'Share the details. We’ll take it from here.'}</p></div><div className="admin-tabs"><button className={screen === 'create' ? 'active' : ''} onClick={() => { setScreen('create'); setEditing(null); setError('') }}><Plus size={13} /> New event</button><button className={screen === 'manage' ? 'active' : ''} onClick={() => { setScreen('manage'); setEditing(null); setError('') }}><CalendarDays size={13} /> Manage</button></div></div>
    {screen === 'create' ? <form className="admin-form" onSubmit={submitCreate}><div className="form-row"><label>Event name<input required minLength="2" name="name" placeholder="A night to remember" /></label><label>Event code<input required minLength="2" name="code" placeholder="NIGHT-001" /></label></div><div className="form-row"><label>Venue<input required minLength="2" name="venue" placeholder="Where it all happens" /></label><label>Category<select name="category"><option value="concert">Live music</option><option value="theatre">Arts & culture</option><option value="food">Food & drink</option><option value="conference">Community</option><option value="sports">Sports</option></select></label></div><div className="form-row"><label>Date & time<input type="datetime-local" name="starts_at" defaultValue={dateDefault} required /></label><label>Ticket price (₹)<input type="number" name="price" min="0" step="0.01" placeholder="1200" required /></label></div><div className="form-row"><label>Available spots<input type="number" name="seats" min="0" max="2000000" placeholder="120" required /></label><label>Description<input name="description" maxLength="4000" placeholder="What should people know?" /></label></div>{error && <div className="form-error">{error}</div>}<button className="primary-button">Publish event <ArrowRight size={16} /></button></form> : editing ? <form className="admin-form edit-event-form" onSubmit={submitUpdate}><div className="edit-event-title"><button type="button" className="back-link" onClick={() => { setEditing(null); setError('') }}>← All events</button><strong>Editing {editing.name}</strong></div><div className="form-row"><label>Event name<input required minLength="2" name="name" defaultValue={editing.name} /></label><label>Event code<input required minLength="2" name="code" defaultValue={editing.code} /></label></div><div className="form-row"><label>Venue<input required minLength="2" name="venue" defaultValue={editing.venue} /></label><label>Category<select name="category" defaultValue={editing.category}><option value="concert">Live music</option><option value="theatre">Arts & culture</option><option value="food">Food & drink</option><option value="conference">Community</option><option value="sports">Sports</option></select></label></div><div className="form-row"><label>Date & time<input type="datetime-local" name="starts_at" defaultValue={eventDefault} required /></label><label>Ticket price (₹)<input type="number" name="price" min="0" step="0.01" defaultValue={editing.price} required /></label></div><div className="form-row"><label>Available spots<input type="number" name="seats" min="0" max="2000000" defaultValue={editing.seats_available} required /></label><label>Description<input name="description" maxLength="4000" defaultValue={editing.description} /></label></div>{error && <div className="form-error">{error}</div>}<button className="primary-button">Save changes <Check size={16} /></button></form> : loadingEvents ? <div className="loading-state"><span className="loader" /> Loading your events…</div> : <div className="manage-event-list">{error && <div className="form-error">{error}</div>}{managementEvents.length === 0 ? <EmptyState icon={<CalendarDays />} title="No upcoming events to manage." body="Create a new event and it will show up here." action="Create event" onClick={() => setScreen('create')} /> : managementEvents.map(event => <ManageEventRow key={event.id} event={event} onEdit={() => { setEditing(event); setError('') }} onAddSeats={onAddSeats} onDelete={onDelete} />)}</div>}
  </div></div>
}

function ManageEventRow({ event, onEdit, onAddSeats, onDelete }) {
  const [seats, setSeats] = useState('')
  const date = dateParts(event.starts_at)
  return <article className="manage-event-row"><div className="manage-event-top"><div className="booking-date"><strong>{date.day}</strong><span>{date.month}</span></div><div className="manage-event-info"><span className="event-time">{date.weekday.toUpperCase()} · {date.time} · {event.code}</span><h3>{event.name}</h3><div className="event-venue"><MapPin size={14} />{event.venue}</div></div><div className="manage-event-count"><strong>{event.seats_available}</strong><span>spots left</span></div></div><div className="manage-event-tools"><button className="manage-action" onClick={onEdit}>Edit details</button><form className="add-seats-form" onSubmit={submit => { submit.preventDefault(); const value = Number(seats); if (value > 0) onAddSeats(event.id, value).then(ok => ok && setSeats('')) }}><input type="number" min="1" max="2000000" value={seats} onChange={change => setSeats(change.target.value)} aria-label={`Seats to add to ${event.name}`} placeholder="Add spots" required /><button type="submit"><Plus size={13} /> Add seats</button></form><button className="manage-delete" onClick={() => { if (window.confirm(`Delete “${event.name}”? This can’t be undone.`)) onDelete(event.id) }}>Delete</button></div></article>
}

export default App
