# Hindi Mystery Video Factory (GitHub + Google Colab)

बिना PC पर कुछ भारी इंस्टॉल किए, सीधे **Google Colab** पर 1080p **Hindi Mystery / Documentary** YouTube वीडियो बनाएं — **edge-tts** (फ्री हिंदी वॉइसओवर), **Ken Burns Zoom/Pan**, **डार्क सिनेमैटिक ग्रेड**, **हिंदी सबटाइटल**, और **बैकग्राउंड म्यूज़िक मिक्सिंग** (*Elegy - Wayne Jones* सपोर्ट के साथ)।

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Akashgoswami580/hindi-mystery-video-factory/blob/main/Mystery_Video_Factory.ipynb)

## तेज़ शुरुआत (Quick Start)
1. ऊपर **Open in Colab** बटन पर क्लिक करें।
2. *(Optional)* **YouTube Studio → Audio Library** से **"Elegy" – Wayne Jones** डाउनलोड करके अपने Google Drive में `Mystery_Video_Factory/bgm.mp3` नाम से रख दें। *(अगर नहीं रखा है, तो नोटबुक अपने-आप एक सस्पेंस एम्बिएंट ड्रोन म्यूज़िक बना देगा!)*
3. Colab में **Runtime → Run all** दबाएं।
4. तैयार **1080p MP4 वीडियो**, **SRT सबटाइटल**, और **Thumbnail** सीधे आपके Google Drive में सेव हो जाएंगे और डाउनलोड के लिए मिल जाएंगे।

## नया वीडियो कैसे जोड़ें?
1. `episodes/` के अंदर नया फ़ोल्डर बनाएं (जैसे `ep02_roopkund/`).
2. उसमें `images/` फ़ोल्डर (16:9 इमेजेज़) और `scenes.json` डालें।
3. GitHub पर push करें, और Colab में `EPISODE = "ep02_roopkund"` चुनकर **Run all** दबाएं।

## फ़ोल्डर स्ट्रक्चर
- `Mystery_Video_Factory.ipynb` — वन-क्लिक Google Colab नोटबुक
- `render_video.py` — पूरा ऑटो-रेंडरिंग इंजन (edge-tts + FFmpeg + subtitles + BGM mix)
- `episodes/ep01_mona_lisa/` — वेरिफाइड डेमो एपिसोड (5 सच्चे रहस्य + 6 इमेजेज़ + Thumbnail + SEO)
