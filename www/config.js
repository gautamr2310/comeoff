// ComeOff test build settings. After the Android build runs on GitHub, put the APK link here, e.g.
// window.COMEOFF_APK = 'https://github.com/<your-username>/comeoff/releases/latest/download/ComeOff.apk';
window.COMEOFF_APK = '';

// true: first-time visitors see the welcome screen (what ComeOff does, Browse rides, sign in). They can browse and
// plan without an account; the app asks for sign-in only to save a ride, plan a group ride or go live.
// false: no welcome screen at all. Preview the welcome screen any time with https://comeoff.in/?gate=1
window.COMEOFF_SIGNIN_REQUIRED = true;

// Push-to-talk voice in group rides. Off until it has been tested on real rides.
// Testers can turn it on for their own phone with https://comeoff.in/?voice=1 (and off again with ?voice=0).
window.COMEOFF_VOICE = false;

// The reel behind the ad that is running now. Instagram and Facebook visitors whose link names no reel land on these rides.
// Ids are in REELS in index.html (sunrise, halfday, water, hairpins, ...). A link can name its own: https://comeoff.in/?utm_source=ig&reel=halfday
window.COMEOFF_AD_REEL = 'sunrise';
