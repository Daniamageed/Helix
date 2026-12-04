import { Link } from 'react-router-dom'

// شعار Healix (قلب + نبض) من تصميمج، مشترك بين الـ landing وباقي الصفحات.
export default function Logo() {
  return (
    <Link
      to="/"
      aria-label="Healix home"
      className="flex items-center gap-3.5 rounded-[10px] text-[26px] sm:text-[30px] font-medium tracking-[-0.01em] text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[6px] focus-visible:outline-white"
    >
      <svg width="44" height="40" viewBox="0 0 44 40" fill="none" aria-hidden="true">
        <path
          d="M22 37C22 37 3 26 3 13.5C3 7.7 7.4 3 12.8 3c3.5 0 6.6 1.9 9.2 5.4C24.6 4.9 27.7 3 31.2 3 36.6 3 41 7.7 41 13.5 41 26 22 37 22 37Z"
          stroke="#fff"
          strokeWidth="3"
          strokeLinejoin="round"
        />
        <path
          d="M9 20h7l3-7 5 14 3.5-9H35"
          stroke="#fff"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span>Healix</span>
    </Link>
  )
}
