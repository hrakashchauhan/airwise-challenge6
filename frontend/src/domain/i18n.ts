export type AppLocale = 'en' | 'hi';

export type I18nStrings = {
  navToday: string;
  navExplore: string;
  navPlan: string;
  navTrends: string;
  navLearning: string;
  navSaved: string;
  navSettings: string;
  brandTagline: string;
  dataModeLabel: string;
  demoFixture: string;
  liveApi: string;
  refresh: string;
  footerDisclaimer: string;
  alertsStatusLink: string;
  privacySettingsLink: string;
  signInLink: string;
  todayEyebrow: string;
  todayNextActionsHeading: string;
  todaySaveCheck: string;
  todayPinPlace: string;
  todayUseLocation: string;
  todayChangeLocation: string;
  todayTailorPlan: string;
  todayHouseholdEyebrow: string;
  todayOpenIndoor: string;
  welcomeEyebrow: string;
  welcomeHeading: string;
  welcomeBody: string;
  welcomeChooseStart: string;
  exploreLocationsBtn: string;
  continueGuestBtn: string;
  welcomePrivacyNote: string;
  signInOrRegister: string;
  planHeadingPrefix: string;
  planIndoorHeading: string;
  planIndoorUnmeasured: string;
  settingsHeading: string;
  settingsAppearanceEyebrow: string;
  settingsLanguageLabel: string;
  settingsLanguageHelp: string;
  settingsThemeLabel: string;
};

const DICTIONARY: Record<AppLocale, I18nStrings> = {
  en: {
    navToday: 'Today',
    navExplore: 'Explore & Map',
    navPlan: 'Daily Plan',
    navTrends: 'Trends & History',
    navLearning: 'Local Learning',
    navSaved: 'Saved Places',
    navSettings: 'Settings',
    brandTagline: 'Air clarity & daily planning',
    dataModeLabel: 'Data mode:',
    demoFixture: 'Demo fixture',
    liveApi: 'Live API',
    refresh: 'Refresh',
    footerDisclaimer:
      'AIRWISE supports practical daily choices using source-attributed environmental context. It does not measure personal inhaled dose or provide medical advice.',
    alertsStatusLink: 'Alerts status',
    privacySettingsLink: 'Privacy & settings',
    signInLink: 'Sign in',
    todayEyebrow: 'SELECTED AREA',
    todayNextActionsHeading: 'Your next actions',
    todaySaveCheck: 'Save this air check',
    todayPinPlace: 'Pin place',
    todayUseLocation: 'Use my location',
    todayChangeLocation: 'Change location',
    todayTailorPlan: 'Tailor daily plan',
    todayHouseholdEyebrow: 'HOUSEHOLD AIR',
    todayOpenIndoor: 'Open indoor air check',
    welcomeEyebrow: 'WELCOME TO AIRWISE',
    welcomeHeading: 'Your day, understood—with clarity you can trust.',
    welcomeBody:
      'Check ambient air-quality context for Indian cities, inspect exact model or station provenance, and build practical daily steps for your routine and household without creating an account.',
    welcomeChooseStart: 'Choose how to start',
    exploreLocationsBtn: 'Explore locations',
    continueGuestBtn: 'Continue as guest',
    welcomePrivacyNote:
      'Location permission is optional and never stored without your action.',
    signInOrRegister: 'Sign in or register',
    planHeadingPrefix: 'A practical plan for',
    planIndoorHeading: 'A quick indoor-air check',
    planIndoorUnmeasured: 'Indoor air has not been measured',
    settingsHeading: 'Your preferences, your choice',
    settingsAppearanceEyebrow: 'APPEARANCE, LANGUAGE & ACCESSIBILITY',
    settingsLanguageLabel: 'Interface language',
    settingsLanguageHelp:
      'Switch shell and core guidance copy between English and Hindi. Saved to your profile when signed in.',
    settingsThemeLabel: 'Color appearance',
  },
  hi: {
    navLearning: 'Local Learning',
    navToday: 'आज',
    navExplore: 'स्थान और मानचित्र',
    navPlan: 'दैनिक योजना',
    navTrends: 'रुझान और इतिहास',
    navSaved: 'सहेजे गए स्थान',
    navSettings: 'सेटिंग्स',
    brandTagline: 'वायु स्पष्टता और दैनिक योजना',
    dataModeLabel: 'डेटा मोड:',
    demoFixture: 'डेमो उदाहरण',
    liveApi: 'लाइव API',
    refresh: 'रीफ़्रेश',
    footerDisclaimer:
      'AIRWISE स्रोत-आधारित जानकारी से व्यावहारिक दैनिक निर्णय लेने में मदद करता है। यह व्यक्तिगत जोखिम माप या चिकित्सीय सलाह नहीं देता।',
    alertsStatusLink: 'अलर्ट स्थिति',
    privacySettingsLink: 'गोपनीयता और सेटिंग्स',
    signInLink: 'साइन इन',
    todayEyebrow: 'चयनित क्षेत्र',
    todayNextActionsHeading: 'आपके अगले कदम',
    todaySaveCheck: 'यह एयर चेक सहेजें',
    todayPinPlace: 'स्थान पिन करें',
    todayUseLocation: 'मेरा स्थान उपयोग करें',
    todayChangeLocation: 'स्थान बदलें',
    todayTailorPlan: 'योजना अनुकूलित करें',
    todayHouseholdEyebrow: 'घर के भीतर की हवा',
    todayOpenIndoor: 'इनडोर हवा जांच खोलें',
    welcomeEyebrow: 'AIRWISE में आपका स्वागत है',
    welcomeHeading: 'आपका दिन, स्पष्ट और भरोसेमंद हवा जानकारी के साथ।',
    welcomeBody:
      'भारतीय शहरों के लिए बाहरी हवा का संदर्भ देखें, सटीक मॉडल या स्टेशन स्रोत जांचें, और बिना खाता बनाए अपनी दिनचर्या व घर के लिए व्यावहारिक कदम तैयार करें।',
    welcomeChooseStart: 'शुरू करने का तरीका चुनें',
    exploreLocationsBtn: 'स्थान खोजें',
    continueGuestBtn: 'अतिथि के रूप में जारी रखें',
    welcomePrivacyNote:
      'स्थान की अनुमति वैकल्पिक है और आपकी कार्रवाई के बिना सहेजी नहीं जाती।',
    signInOrRegister: 'साइन इन या नया खाता',
    planHeadingPrefix: 'दैनिक योजना:',
    planIndoorHeading: 'घर के भीतर हवा की त्वरित जांच',
    planIndoorUnmeasured: 'घर के भीतर की हवा मापी नहीं गई है',
    settingsHeading: 'आपकी प्राथमिकताएं, आपकी पसंद',
    settingsAppearanceEyebrow: 'रूप, भाषा और सुलभता',
    settingsLanguageLabel: 'इंटरफ़ेस भाषा',
    settingsLanguageHelp:
      'प्रमुख नेविगेशन और दैनिक मार्गदर्शन को अंग्रेज़ी या हिन्दी में देखें। साइन इन होने पर प्रोफ़ाइल में सहेजा जाता है।',
    settingsThemeLabel: 'रंग थीम',
  },
};

export function getStrings(locale: AppLocale): I18nStrings {
  return DICTIONARY[locale] ?? DICTIONARY.en;
}
