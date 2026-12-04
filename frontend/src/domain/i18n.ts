export type AppLocale = 'en' | 'hi';

export type I18nStrings = {
  // Navigation - simplified to user tasks
  navToday: string;
  navExplore: string;
  navPlan: string;
  navTrends: string;
  navLearning: string;
  navSaved: string;
  navSettings: string;
  
  // Brand
  brandTagline: string;
  dataModeLabel: string;
  demoFixture: string;
  liveApi: string;
  refresh: string;
  
  // Footer
  footerDisclaimer: string;
  alertsStatusLink: string;
  privacySettingsLink: string;
  signInLink: string;
  
  // Today page - simplified
  todayEyebrow: string;
  todayNextActionsHeading: string;
  todaySaveCheck: string;
  todayPinPlace: string;
  todayUseLocation: string;
  todayChangeLocation: string;
  todayTailorPlan: string;
  todayHouseholdEyebrow: string;
  todayOpenIndoor: string;
  
  // Welcome - value-focused
  welcomeEyebrow: string;
  welcomeHeading: string;
  welcomeBody: string;
  welcomeChooseStart: string;
  exploreLocationsBtn: string;
  continueGuestBtn: string;
  welcomePrivacyNote: string;
  signInOrRegister: string;
  
  // Plan page - simplified
  planHeadingPrefix: string;
  planIndoorHeading: string;
  planIndoorUnmeasured: string;
  
  // Settings
  settingsHeading: string;
  settingsAppearanceEyebrow: string;
  settingsLanguageLabel: string;
  settingsLanguageHelp: string;
  settingsThemeLabel: string;
  
  // Common UI - plain language
  loading: string;
  retry: string;
  error: string;
  noData: string;
  noDataAction: string;
  sourceLabel: string;
  lastUpdated: string;
  airQuality: string;
  recommendations: string;
  viewDetails: string;
  hideDetails: string;
  
  // Air quality bands - plain language
  bandLower: string;
  bandElevated: string;
  bandHigh: string;
  bandVeryHigh: string;
  bandUnknown: string;
  
  // Data types - plain language
  dataTypeObservation: string;
  dataTypeForecast: string;
  dataTypeModel: string;
  dataTypeUnavailable: string;
  
  // Freshness - plain language
  freshnessFresh: string;
  freshnessDelayed: string;
  freshnessStale: string;
  freshnessUnknown: string;
  
  // Errors - helpful
  errorLocationDenied: string;
  errorLocationTimeout: string;
  errorLocationUnavailable: string;
  errorNetwork: string;
  errorApiNotConfigured: string;
  errorNoStationsNearby: string;
  
  // Actions - clear verbs
  actionCheckAir: string;
  actionSaveCheck: string;
  actionPinPlace: string;
  actionViewPlan: string;
  actionViewMap: string;
  actionViewTrends: string;
  actionOpenSettings: string;
  
  // Indoor - plain language
  indoorCooking: string;
  indoorSmoke: string;
  indoorVentilation: string;
  indoorGuidance: string;
  
  // Personas - plain language
  personaResident: string;
  personaStudent: string;
  personaOutdoorWorker: string;
  personaCaregiver: string;
  personaCook: string;
  personaOlderAdult: string;
  
  // Budget - plain language
  budgetNoCost: string;
  budgetLowCost: string;
  budgetFlexible: string;
  
  // Routines - plain language
  routineHome: string;
  routineCommute: string;
  routineOutdoorWork: string;
  routineSchool: string;
  routineCooking: string;
  routineExercise: string;
  routineCaregiving: string;
  
  // Goals - plain language
  goalAwareness: string;
  goalSafeCommute: string;
  goalCleanerCooking: string;
  goalProtectChildren: string;
  goalOutdoorFitness: string;
  goalReduceDust: string;
  
  // Time of day - plain language
  timeAny: string;
  timeMorning: string;
  timeMidday: string;
  timeEvening: string;
  timeNight: string;
};

const DICTIONARY: Record<AppLocale, I18nStrings> = {
  en: {
    // Navigation - simplified to user tasks
    navToday: 'Today',
    navExplore: 'Places',
    navPlan: 'My Plan',
    navTrends: 'Trends & History',
    navLearning: 'Learn',
    navSaved: 'Saved',
    navSettings: 'Settings',
    
    // Brand
    brandTagline: 'Clear air info for daily decisions',
    dataModeLabel: 'Data mode:',
    demoFixture: 'Demo data',
    liveApi: 'Live data',
    refresh: 'Refresh',
    
    // Footer
    footerDisclaimer: 'AIRWISE helps with daily choices using verified air-quality info. Not medical advice.',
    alertsStatusLink: 'Alerts',
    privacySettingsLink: 'Privacy',
    signInLink: 'Sign in',
    
    // Today page - simplified
    todayEyebrow: 'YOUR LOCATION',
    todayNextActionsHeading: 'Recommended for you',
    todaySaveCheck: 'Save this check',
    todayPinPlace: 'Save place',
    todayUseLocation: 'Use my location',
    todayChangeLocation: 'Change location',
    todayTailorPlan: 'Customize plan',
    todayHouseholdEyebrow: 'INDOOR AIR',
    todayOpenIndoor: 'Check indoor air',
    
    // Welcome - value-focused
    welcomeEyebrow: 'WELCOME TO AIRWISE',
    welcomeHeading: 'Know your air. Plan your day.',
    welcomeBody: 'Get clear, trustworthy air-quality info for Indian cities. See what it means for your routine, your home, and your family — all without an account.',
    welcomeChooseStart: 'Get started',
    exploreLocationsBtn: 'Find a place',
    continueGuestBtn: 'Continue as guest',
    welcomePrivacyNote: 'Location is optional. Never stored without your permission.',
    signInOrRegister: 'Sign in to sync across devices',
    
    // Plan page - simplified
    planHeadingPrefix: 'Your daily plan for',
    planIndoorHeading: 'Quick indoor air check',
    planIndoorUnmeasured: 'Indoor air not measured',
    
    // Settings
    settingsHeading: 'Your preferences',
    settingsAppearanceEyebrow: 'Appearance & language',
    settingsLanguageLabel: 'Language',
    settingsLanguageHelp: 'Switch between English and Hindi. Saved to your profile when signed in.',
    settingsThemeLabel: 'Theme',
    
    // Common UI - plain language
    loading: 'Loading…',
    retry: 'Try again',
    error: 'Something went wrong',
    noData: 'No air-quality data available right now',
    noDataAction: 'Try another place or check back later',
    sourceLabel: 'Source',
    lastUpdated: 'Updated',
    airQuality: 'Air quality',
    recommendations: 'Recommendations',
    viewDetails: 'Show details',
    hideDetails: 'Hide details',
    
    // Air quality bands - plain language
    bandLower: 'Good',
    bandElevated: 'Moderate',
    bandHigh: 'Unhealthy for some',
    bandVeryHigh: 'Unhealthy',
    bandUnknown: 'Unknown',
    
    // Data types - plain language
    dataTypeObservation: 'Live station reading',
    dataTypeForecast: 'Forecast',
    dataTypeModel: 'Regional estimate',
    dataTypeUnavailable: 'Not available',
    
    // Freshness - plain language
    freshnessFresh: 'Just now',
    freshnessDelayed: 'Recent',
    freshnessStale: 'Outdated',
    freshnessUnknown: 'Unknown',
    
    // Errors - helpful
    errorLocationDenied: 'Location permission declined. You can search for a place instead.',
    errorLocationTimeout: 'Location request timed out. Try searching for a place.',
    errorLocationUnavailable: 'Location not available. Search for a place instead.',
    errorNetwork: 'Connection issue. Check your internet and try again.',
    errorApiNotConfigured: 'Air-quality service not configured. Using general guidance.',
    errorNoStationsNearby: 'No nearby monitoring stations. Showing regional estimate.',
    
    // Actions - clear verbs
    actionCheckAir: 'Check air quality',
    actionSaveCheck: 'Save this check',
    actionPinPlace: 'Save this place',
    actionViewPlan: 'View my plan',
    actionViewMap: 'View map',
    actionViewTrends: 'View history',
    actionOpenSettings: 'Open settings',
    
    // Indoor - plain language
    indoorCooking: 'Cooking or burning indoors',
    indoorSmoke: 'Visible smoke indoors',
    indoorVentilation: 'Limited ventilation',
    indoorGuidance: 'Outdoor readings don\'t measure your room. Cooking, incense, and window access change what\'s best.',
    
    // Personas - plain language
    personaResident: 'General resident',
    personaStudent: 'Student / commuter',
    personaOutdoorWorker: 'Outdoor worker',
    personaCaregiver: 'Parent / caregiver',
    personaCook: 'Household cook',
    personaOlderAdult: 'Older adult',
    
    // Budget - plain language
    budgetNoCost: 'Free options only',
    budgetLowCost: 'Low-cost options',
    budgetFlexible: 'Any budget',
    
    // Routines - plain language
    routineHome: 'At home',
    routineCommute: 'Daily commute',
    routineOutdoorWork: 'Outdoor work',
    routineSchool: 'School / campus',
    routineCooking: 'Cooking',
    routineExercise: 'Walk / exercise',
    routineCaregiving: 'Caregiving',
    
    // Goals - plain language
    goalAwareness: 'General awareness',
    goalSafeCommute: 'Safer commute',
    goalCleanerCooking: 'Cleaner cooking air',
    goalProtectChildren: 'Protect children',
    goalOutdoorFitness: 'Outdoor fitness',
    goalReduceDust: 'Reduce dust',
    
    // Time of day - plain language
    timeAny: 'Any time today',
    timeMorning: 'Morning',
    timeMidday: 'Midday',
    timeEvening: 'Evening',
    timeNight: 'Night',
  },
  hi: {
    // Navigation - simplified to user tasks
    navToday: 'आज',
    navExplore: 'स्थान',
    navPlan: 'मेरी योजना',
    navTrends: 'रुझान और इतिहास',
    navLearning: 'सीखें',
    navSaved: 'सहेजे गए',
    navSettings: 'सेटिंग्स',
    
    // Brand
    brandTagline: 'दैनिक निर्णयों के लिए स्पष्ट हवा जानकारी',
    dataModeLabel: 'डेटा मोड:',
    demoFixture: 'डेमो डेटा',
    liveApi: 'लाइव डेटा',
    refresh: 'रीफ़्रेश',
    
    // Footer
    footerDisclaimer: 'AIRWISE सत्यापित हवा जानकारी से दैनिक विकल्पों में मदद करता है। चिकित्सीय सलाह नहीं।',
    alertsStatusLink: 'अलर्ट',
    privacySettingsLink: 'गोपनीयता',
    signInLink: 'साइन इन',
    
    // Today page - simplified
    todayEyebrow: 'आपका स्थान',
    todayNextActionsHeading: 'आपके लिए सुझाव',
    todaySaveCheck: 'यह जांच सहेजें',
    todayPinPlace: 'स्थान सहेजें',
    todayUseLocation: 'मेरा स्थान उपयोग करें',
    todayChangeLocation: 'स्थान बदलें',
    todayTailorPlan: 'योजना अनुकूलित करें',
    todayHouseholdEyebrow: 'घर के भीतर की हवा',
    todayOpenIndoor: 'इनडोर जांचें',
    
    // Welcome - value-focused
    welcomeEyebrow: 'AIRWISE में आपका स्वागत है',
    welcomeHeading: 'अपनी हवा जानें। अपना दिन प्लान करें।',
    welcomeBody: 'भारतीय शहरों के लिए स्पष्ट, भरोसेमंद हवा-गुणवत्ता जानकारी पाएं। देखें कि इसका आपकी दिनचर्या, घर और परिवार के लिए क्या मतलब है — बिना खाते के।',
    welcomeChooseStart: 'शुरू करें',
    exploreLocationsBtn: 'स्थान खोजें',
    continueGuestBtn: 'अतिथि के रूप में जारी रखें',
    welcomePrivacyNote: 'स्थान वैकल्पिक है। आपकी अनुमति के बिना कभी सहेजा नहीं जाता।',
    signInOrRegister: 'साइन इन करें और डिवाइस में सिंक करें',
    
    // Plan page - simplified
    planHeadingPrefix: 'दैनिक योजना:',
    planIndoorHeading: 'घर के भीतर हवा की त्वरित जांच',
    planIndoorUnmeasured: 'घर के भीतर की हवा मापी नहीं गई',
    
    // Settings
    settingsHeading: 'आपकी प्राथमिकताएं',
    settingsAppearanceEyebrow: 'रूप और भाषा',
    settingsLanguageLabel: 'भाषा',
    settingsLanguageHelp: 'अंग्रेज़ी और हिन्दी के बीच स्विच करें। साइन इन होने पर प्रोफ़ाइल में सहेजा जाता है।',
    settingsThemeLabel: 'थीम',
    
    // Common UI - plain language
    loading: 'लोड हो रहा है…',
    retry: 'फिर से कोशिश करें',
    error: 'कुछ गलत हुआ',
    noData: 'अभी कोई हवा-गुणवत्ता डेटा उपलब्ध नहीं',
    noDataAction: 'दूसरा स्थान आज़माएं या बाद में जांचें',
    sourceLabel: 'स्रोत',
    lastUpdated: 'अपडेट किया गया',
    airQuality: 'हवा की गुणवत्ता',
    recommendations: 'सुझाव',
    viewDetails: 'विवरण दिखाएं',
    hideDetails: 'विवरण छिपाएं',
    
    // Air quality bands - plain language
    bandLower: 'अच्छी',
    bandElevated: 'मध्यम',
    bandHigh: 'कुछ के लिए अस्वास्थ्यकर',
    bandVeryHigh: 'अस्वास्थ्यकर',
    bandUnknown: 'अज्ञात',
    
    // Data types - plain language
    dataTypeObservation: 'लाइव स्टेशन रीडिंग',
    dataTypeForecast: 'पूर्वानुमान',
    dataTypeModel: 'क्षेत्रीय अनुमान',
    dataTypeUnavailable: 'उपलब्ध नहीं',
    
    // Freshness - plain language
    freshnessFresh: 'अभी',
    freshnessDelayed: 'हाल ही में',
    freshnessStale: 'पुराना',
    freshnessUnknown: 'अज्ञात',
    
    // Errors - helpful
    errorLocationDenied: 'स्थान अनुमति अस्वीकृत। आप स्थान खोज सकते हैं।',
    errorLocationTimeout: 'स्थान अनुरोध टाइम आउट। स्थान खोजें।',
    errorLocationUnavailable: 'स्थान उपलब्ध नहीं। स्थान खोजें।',
    errorNetwork: 'कनेक्शन समस्या। इंटरनेट जांचें और पुनः प्रयास करें।',
    errorApiNotConfigured: 'हवा-गुणवत्ता सेवा कॉन्फ़िगर नहीं। सामान्य मार्गदर्शन उपयोग।',
    errorNoStationsNearby: 'आसपास कोई निगरानी स्टेशन नहीं। क्षेत्रीय अनुमान दिखा रहे हैं।',
    
    // Actions - clear verbs
    actionCheckAir: 'हवा जांचें',
    actionSaveCheck: 'यह जांच सहेजें',
    actionPinPlace: 'यह स्थान सहेजें',
    actionViewPlan: 'मेरी योजना देखें',
    actionViewMap: 'मानचित्र देखें',
    actionViewTrends: 'इतिहास देखें',
    actionOpenSettings: 'सेटिंग्स खोलें',
    
    // Indoor - plain language
    indoorCooking: 'घर के अंदर खाना पकाना या जलाना',
    indoorSmoke: 'घर के अंदर दिख रहा धुआं',
    indoorVentilation: 'सीमित वेंटिलेशन',
    indoorGuidance: 'बाहरी रीडिंग आपके कमरे को नहीं मापती। खाना पकाना, अगरबत्ती और खिड़की बदलती हैं कि क्या सबसे अच्छा है।',
    
    // Personas - plain language
    personaResident: 'सामान्य निवासी',
    personaStudent: 'छात्र / यात्री',
    personaOutdoorWorker: 'बाहरी कार्यकर्ता',
    personaCaregiver: 'माता-पिता / देखभालकर्ता',
    personaCook: 'घरेलू रसोइया',
    personaOlderAdult: 'वरिष्ठ नागरिक',
    
    // Budget - plain language
    budgetNoCost: 'मुफ्त विकल्प',
    budgetLowCost: 'कम लागत',
    budgetFlexible: 'कोई भी बजट',
    
    // Routines - plain language
    routineHome: 'घर पर',
    routineCommute: 'दैनिक यात्रा',
    routineOutdoorWork: 'बाहरी काम',
    routineSchool: 'स्कूल / कैंपस',
    routineCooking: 'खाना पकाना',
    routineExercise: 'सैर / व्यायाम',
    routineCaregiving: 'देखभाल',
    
    // Goals - plain language
    goalAwareness: 'सामान्य जागरूकता',
    goalSafeCommute: 'सुरक्षित यात्रा',
    goalCleanerCooking: 'साफ खाना पकाने की हवा',
    goalProtectChildren: 'बच्चों की सुरक्षा',
    goalOutdoorFitness: 'बाहरी फिटनेस',
    goalReduceDust: 'धूल कम करें',
    
    // Time of day - plain language
    timeAny: 'आज कभी भी',
    timeMorning: 'सुबह',
    timeMidday: 'दोपहर',
    timeEvening: 'शाम',
    timeNight: 'रात',
  },
};

export function getStrings(locale: AppLocale): I18nStrings {
  return DICTIONARY[locale] ?? DICTIONARY.en;
}
