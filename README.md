# 🎤🟣 دستیار دیکته فارسی (Windows)

ابزار سبک برای دیکتهٔ فارسی روی ویندوز که گفتار شما را به صورت لحظه‌ای تایپ می‌کند. مناسب برای پیام‌رسان‌ها، ویرایشگرها و مرورگرها.  
ساخته‌شده روی Speechmatics Real-time API ⚡️ و بهینه برای فارسی 🇮🇷.

## ✨ قابلیت‌ها
- ⌨️ تایپ بلادرنگ متن فارسی در هر برنامهٔ ویندوز
- 🎚️ کلید میانبر سراسری برای شروع/توقف
- 🔁 ضبط پیوسته با بازیابی خودکار پس از سکوت
- 🟪 آیکن System Tray با منو (Start/Stop, Restart, Exit)
- 📄 پیکربندی ساده با config.json (کلید API و کلید میانبر)
- 🔒 امنیت: در نسخهٔ اجرایی، کلید API فقط از config.json خوانده می‌شود

## 📦 شروع سریع (نسخهٔ اجرایی .exe)
1) فایل SpeechDictation.exe را اجرا کنید.  
2) یک فایل config.json کنار فایل exe قرار دهید:

یک API KEY رایگان برای تست داخل برنامه هست.

```json
{
  "api_key": "laBFvVTo4CCsNKnBkoKnyOHZbPxjKsnd",
  "hotkey": "ctrl+`"
}
```

نکات:
- مقدار api_key را از داشبورد Speechmatics دریافت کنید.
- hotkey قابل تغییر است؛ مثال‌ها: "ctrl+alt+space", "ctrl+shift+d"
- پس از اجرای برنامه، آیکن میکروفون در Tray ظاهر می‌شود. برای شروع/توقف از کلید میانبر استفاده کنید.

⚠️ امنیت
- در نسخهٔ اجرایی، برنامه فقط از config.json کلید API را می‌خواند و فایل .env را نادیده می‌گیرد.
- اگر api_key در config.json تنظیم نشده باشد، برنامه اجرا نمی‌شود و پیام خطا نمایش می‌دهد.

## 🧩 ساخت فایل اجرایی (Developer)
پیش‌نیازها:
- Python 3.10+
- Windows 10/11

نصب وابستگی‌ها (اولین اجرا به‌صورت خودکار هم انجام می‌شود):
```
pip install pyinstaller pystray pillow keyboard websocket-client python-dotenv pyperclip pynput speechmatics-rt pyaudio
```

ساخت exe و تولید config.json کنار آن:
```
python packager.py --hotkey "ctrl+`"
```

توضیحات ساخت:
- در زمان build، اسکریپت [python.build_exe()](packager.py:39) مقدار api_key را از فایل .env پروژه می‌خواند و داخل config.json می‌نویسد.
- فایل .env داخل بستهٔ اجرایی کپی نمی‌شود.
- در زمان اجرا، exe فقط از config.json می‌خواند؛ هر منبع دیگری مثل .env نادیده گرفته می‌شود.

مسیر خروجی:
- exe: dist/SpeechDictation/SpeechDictation.exe
- config: dist/SpeechDictation/config.json

## ⚙️ اجرای نسخهٔ سورس (اختیاری)
برای توسعه و اجرای مستقیم از سورس:
```
pip install -r requirements.txt  # در صورت وجود
python ui.py
```

رفتار کلیدها در حالت توسعه:
- برنامه [python.DictationApp.__init__()](ui.py:89) ابتدا .env را (اگر وجود داشته باشد) بارگذاری می‌کند.
- اگر کنار برنامه config.json باشد، hotkey و api_key از آن اعمال شده و بر .env اولویت دارد.

## 🔒 نکات امنیتی
- در نسخهٔ exe، مسیر خواندن کلید API به‌طور سختگیرانه فقط config.json است:
  - اعمال این سیاست در [python.DictationApp.__init__()](ui.py:89)، [python.main()](backend.py:424) و [python.load_api_key()](backend.py:416) انجام شده است.
- کلید را در اختیار دیگران قرار ندهید و فایل config.json را امن نگه دارید.

## 🖱️ کلید میانبر
- مقدار پیش‌فرض: ctrl+`
- قابل تغییر از طریق config.json
- ثبت و استفاده: [python.DictationApp.setup_hotkey()](ui.py:475)

## 🧪 تست و عیب‌یابی
- اگر صدا به متن تبدیل نمی‌شود:
  - اتصال اینترنت را بررسی کنید.
  - api_key را در config.json بررسی کنید.
  - فایروال/پراکسی را موقتاً غیرفعال کنید.
- اگر کلید میانبر عمل نمی‌کند:
  - hotkey را تغییر دهید (برخی ترکیب‌ها ممکن است با برنامه‌های دیگر تداخل داشته باشند).
- اگر برنامه اجرا شد ولی متنی تایپ نمی‌شود:
  - پنجرهٔ هدف باید فوکوس داشته باشد.
  - مسیر Paste (Clipboard) به‌صورت پیش‌فرض استفاده می‌شود؛ برنامهٔ مقصد را بررسی کنید.

## 🪵 لاگ‌ها
- لاگ UI: ui_debug.log
- لاگ Backend: backend_debug.log
در صورت بروز مشکل، فایل‌های فوق را برای بررسی ارسال کنید.

## 🧠 نحوهٔ کار به اختصار
1) با زدن کلید میانبر، UI به Backend (WebSocket محلی روی 127.0.0.1:8753) فرمان start می‌دهد.
2) Backend میکروفون را باز کرده و صوت را به سرور Speechmatics ارسال می‌کند.
3) متن بازگشتی به صورت قطعه‌ای به UI فرستاده و بلافاصله در برنامهٔ فوکوس‌شده تایپ می‌شود.

ارجاعات کد:
- اتصال و مدیریت: [python.IPCServer.handler()](backend.py:388)
- شروع/توقف: [python.IPCServer._handle_message()](backend.py:335)
- دریافت نتایج نهایی: [python.RealtimeTranscriber._runner()](backend.py:127)
- تایپ یونیکد: [python.DictationApp.type_text_unicode()](ui.py:359)

## 📣 برنامهٔ آینده
- تنظیمات کاربرپسند (زبان، partials، max_delay، digit mode، auto-space)
- علامت پایان گفتار و نشانه‌های بصری
- تبدیل ارقام لاتین/فارسی و بهبود علائم سجاوندی

## 🤝 مشارکت
Pull Request خوشحال‌مان می‌کند! ایده‌ها و باگ‌ها را در Issue‌ها مطرح کنید.

---
ساخته‌شده با ❤️ برای فارسی‌زبانان.