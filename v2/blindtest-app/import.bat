@echo off
cd /d "%~dp0"
if "%YOUTUBE_API_KEY%"=="" (
  set /p YOUTUBE_API_KEY=Paste your YouTube API key and press Enter: 
)
setx YOUTUBE_API_KEY "%YOUTUBE_API_KEY%" >nul
:again
echo.
set "LINK="
set /p LINK=Paste a YouTube playlist link (or just press Enter to quit): 
if "%LINK%"=="" goto end
set "GENRE="
set /p GENRE=Genre for these songs (e.g. pop, rock, rap - or press Enter to skip): 
if "%GENRE%"=="" (
  python songs.py "%LINK%"
) else (
  python songs.py "%LINK%" --genre "%GENRE%"
)
echo.
echo Done. Refresh the app on your iPhone to see the new songs.
goto again
:end