# Financial news

Search the latest BBC and Guardian business feeds by company or topic. The app shows up to five stories matching all query words, with headline matches first. Each card includes the original publisher link and, when available, a relevant sentence from the feed description and a publication date. No API key is required.

## Deploy from an iPad

1. Save the ZIP to Files. In Files → Downloads (or your chosen folder), tap the ZIP once to extract it.
2. In Safari, sign in to [GitHub](https://github.com/new) and create a public repository named financial-news. Leave the initialization options unchecked.
3. On the empty repository page tap **uploading an existing file**, then **choose your files**. In the Files picker, open the extracted folder, select all five files and confirm. Tap **Commit changes**. The repository's top level should show app.py, financial_news.py, requirements.txt, README.md and test_financial_news.py. Note the branch name, usually main.
4. Open [Streamlit Community Cloud](https://share.streamlit.io/) in Safari and sign in. Connect your GitHub account and authorize access to the repository when prompted.
5. Tap **Create app** and choose the option to deploy from GitHub. Select your financial-news repository, its branch, and app.py as the main file. If a repository selector is unavailable, use the GitHub file URL for app.py. Tap **Deploy**. Community Cloud installs requirements.txt automatically.
6. When the app loads, bookmark its streamlit.app address. If a build fails, open **Manage app** and inspect the logs. For a missing app.py or financial_news module, check that both Python files are together at the repository root and the main file path is app.py.

## Check the deployment in Safari

Submit an empty search to see the input prompt. Then open the BBC Business or Guardian Business page, pick a distinctive word from a current headline, and search for it. Tap **Read original article** on a matching card and confirm that the publisher and headline agree. Feed contents change throughout the day. A query such as xqzz987654 should show the no-match message when a feed is available.

The included offline search tests can also run with python -m unittest -v on a computer with Python. Deployment and browser use require no Python installation on the iPad.
