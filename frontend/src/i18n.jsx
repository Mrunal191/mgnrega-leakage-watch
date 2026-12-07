import { createContext, useContext, useState } from 'react'

const HI = {
  'Home': 'मुख्य पृष्ठ',
  'Area Drill-down': 'क्षेत्रवार विश्लेषण',
  'Workers Register': 'श्रमिक रजिस्टर',
  'Works & Measurement': 'कार्य एवं माप',
  'Collusion Rings': 'साठगांठ नेटवर्क',
  'Audit Cases': 'ऑडिट प्रकरण',
  'Reports': 'रिपोर्ट',
  'Methodology': 'कार्यप्रणाली',
  'Data Sources': 'डेटा स्रोत',
  'Real Data — India': 'वास्तविक डेटा — भारत',
  'MGNREGA Leakage Watch': 'मनरेगा रिसाव निगरानी',
  'Audit Analytics Portal for Programme Officers': 'कार्यक्रम अधिकारियों हेतु ऑडिट विश्लेषण पोर्टल',
  'Skip to main content': 'मुख्य सामग्री पर जाएं',
  'Screen Reader Access': 'स्क्रीन रीडर एक्सेस',
  'Officer Login': 'अधिकारी लॉगिन',
  'Logout': 'लॉग आउट',
  "What's New": 'नया क्या है',
  'Key Statistics': 'प्रमुख आँकड़े',
  'Workers analysed': 'विश्लेषित श्रमिक',
  'Workers flagged': 'चिन्हित श्रमिक',
  'Works flagged': 'चिन्हित कार्य',
  'Collusion rings': 'साठगांठ नेटवर्क',
  'Total expenditure': 'कुल व्यय',
  'Amount under review': 'जांचाधीन राशि',
  'District-wise leakage exposure': 'जिलावार रिसाव जोखिम',
  'Panchayats needing attention': 'ध्यान देने योग्य पंचायतें',
  'Red-flag signals': 'चेतावनी संकेत',
  'Risk score': 'जोखिम अंक',
  'Search worker, job card, work or panchayat': 'श्रमिक, जॉब कार्ड, कार्य या पंचायत खोजें',
  'Ask Sahayak': 'सहायक से पूछें',
  'Why flagged': 'चिन्हित होने का कारण',
  'Download CSV': 'CSV डाउनलोड करें',
  'District': 'जिला', 'Block': 'ब्लॉक', 'Gram Panchayat': 'ग्राम पंचायत',
  'Exposure': 'जोखिम %', 'High': 'उच्च', 'Medium': 'मध्यम', 'Low': 'निम्न',
  'Status': 'स्थिति', 'Remarks': 'टिप्पणी', 'Save': 'सहेजें',
  'Quick Links': 'त्वरित लिंक',
  'Last updated': 'अंतिम अद्यतन',
  'Disclaimer': 'अस्वीकरण',
}

const Ctx = createContext({ lang: 'en', t: s => s, setLang: () => {} })

export function LangProvider({ children }) {
  const [lang, setLangState] = useState(() => {
    try { return localStorage.getItem('mw_lang') || 'en' } catch { return 'en' }
  })
  const setLang = l => { setLangState(l); try { localStorage.setItem('mw_lang', l) } catch { /* ignore */ } }
  const t = s => (lang === 'hi' && HI[s]) || s
  return <Ctx.Provider value={{ lang, setLang, t }}>{children}</Ctx.Provider>
}

export const useLang = () => useContext(Ctx)
