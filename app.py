import streamlit as st

from financial_news import FEEDS, search, words


st.set_page_config(page_title="Financial news", layout="centered")
st.title("Financial news")
st.caption("Search recent BBC and Guardian business stories. Each match contains all your keywords.")

with st.form("news_search"):
    query = st.text_input("Company or topic", placeholder="e.g. interest rates")
    submitted = st.form_submit_button("Search", type="primary")

if submitted:
    if not words(query):
        st.info("Enter a company name or topic.")
    else:
        with st.spinner("Checking the latest business feeds…"):
            stories, errors = search(query)
        for error in errors:
            st.warning(error)
        if not stories:
            if len(errors) == len(FEEDS):
                st.error("Both publishers are unavailable. Try again later.")
            else:
                st.info("No matching stories in the available feeds. Try fewer keywords.")
        for story in stories:
            with st.container(border=True):
                st.subheader(story.title)
                st.caption(" · ".join(filter(None, (story.source, story.date))))
                if story.extract and story.extract != story.title:
                    st.write(story.extract)
                st.link_button("Read original article", story.link)
