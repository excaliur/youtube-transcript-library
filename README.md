# YouTube Transcript Library

Save the transcripts of YouTube channels, playlists and videos into your own searchable library, then use them with Claude.

- **Import** a whole channel, a playlist or one video
- **Search** everything you have saved, in English or Chinese, and play the video from that exact moment
- **Organise** with tags and notes
- **Summarise** a video in one paragraph, or **clean up** messy captions, using your own Claude plan
- **Download** a channel, tag, search or selection as one Markdown file, ready to give to Claude

It runs on your computer, in your browser or as a Mac app. There is no account to create, and your library stays on your machine.

## Install with Claude's help

Open Claude Code and paste this:

> Look through this project, tell me in plain English what it does and whether it's safe, then help me install it: https://github.com/excaliur/youtube-transcript-library

## Install it yourself (Mac)

1. Install [Homebrew](https://brew.sh) if you don't have it.
2. In Terminal, install the two tools the app needs:

       brew install python yt-dlp

3. Get the app:

       git clone https://github.com/excaliur/youtube-transcript-library

   Or press the green **Code** button above, choose **Download ZIP**, and open the zip.
4. Open the folder and double-click **Start Library.command**. If macOS blocks it, go to System Settings > Privacy & Security and choose **Open Anyway**.

### Make it a Mac app (optional)

Double-click **Install Mac App.command**. It builds **Transcript Library** on your own Mac and puts it in Applications, so you can open it without Terminal.

- It needs Apple's free command line tools. If they are missing, run `xcode-select --install` in Terminal first. Homebrew normally installs them for you.
- Keep the downloaded folder. Your library stays in it, and the app opens it from there.
- macOS may ask whether the app can use the folder your library is in, and your Downloads folder when you save a file.

### Summaries and clean-up (optional)

Do this once. It needs a paid Claude plan:

    brew install --cask claude-code
    claude auth login

**Windows and Linux:** not tested. With Python 3.9 or newer and yt-dlp installed, `python3 app.py` should start it (`python app.py` on Windows).

## Using it

1. Open **Transcript Library** from Applications, or double-click **Start Library.command** and keep its Terminal window open. Close the window to quit.
2. Paste a link and press **Import**. For a big channel, set **Newest** to 20 first.
3. Click a video to read it. Click a time to play from there.
4. **Copy all** and **Download all** act on everything listed. Tick videos to use only those.

Importing the same link again carries on where it left off, and **Get new videos** checks the channels you imported.

## Privacy and safety

- The app accepts connections only from your own computer.
- It contacts YouTube to list videos, fetch captions and play previews.
- A transcript goes to Claude only when you press **Clean up transcript**, or open **Summary** on a video that has none yet. Claude is run with all its tools switched off, so it can only write text.
- Your library is one file, `library.db`. A daily copy goes into `backups/`, and the last 10 are kept.

## Good to know

- Videos without captions on YouTube have no transcript.
- Automatic captions and AI clean-up both make mistakes. Check the video before quoting someone.
- An import takes roughly 5 to 7 seconds a video. If YouTube limits your connection, wait an hour or more and import again.
- If imports suddenly fail, run `brew upgrade yt-dlp`.
- To update, replace the program files and keep your `library.db`. If you use the Mac app, run **Install Mac App.command** again.

## Fair use

This is a personal, unofficial project, not connected to YouTube or Anthropic. YouTube's terms restrict automated access, so decide for yourself whether you are comfortable using it. Transcripts belong to the video creators: keep them for your own notes and study, and ask before republishing.

## Command line

    python3 library.py add @channelname --limit 20
    python3 library.py search "content strategy" --json
    python3 library.py get VIDEO_LINK
    python3 library.py export --tag hooks
    python3 library.py update

Run the tests with `python3 tests.py`.

## Licence

[MIT](LICENSE). It covers this app's code, not any transcripts you save with it.
