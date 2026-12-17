"""Rebuild the offline highlights edition with the production email template."""
import os
from pathlib import Path
from unittest.mock import patch

from src.render import render

mars = {
    "headline": "Five flights planned. 72 flown on Mars.",
    "image": "mars.jpg",
    "alt": "Ingenuity standing on the rocky surface of Mars",
    "caption": "Ingenuity the day before flight 54. Photo by NASA/JPL-Caltech.",
    "hook": "What do you do with a helicopter that’s finished its mission and still works?",
    "body": "You give it a second job. After five test flights, Ingenuity started scouting terrain for the team driving the Perseverance rover. A 30-day experiment stretched into nearly three years, until a rotor blade took damage on landing.",
    "why": "The rover’s drivers could see the ground ahead from above before committing to a route.",
    "url": "https://www.nasa.gov/news-release/after-three-years-on-mars-nasas-ingenuity-helicopter-mission-ends/",
    "link_text": "See the shadow that revealed the damage",
}
dart = {
    "headline": "Two seconds after this photo, the camera hit an asteroid",
    "image": "dart.jpg",
    "alt": "A rocky field of boulders on the surface of Dimorphos",
    "caption": "The last complete frame from DART. Photo by NASA/Johns Hopkins APL.",
    "hook": "The crash was the plan. The stopwatch was the test.",
    "body": "NASA sent DART straight into Dimorphos, a small asteroid that circles a larger one. Astronomers then timed its next laps. Each orbit took 33 minutes less than before.",
    "why": "The team had set a target of just 73 seconds. The result showed that a spacecraft could measurably change an asteroid’s path.",
    "url": "https://science.nasa.gov/solar-system/asteroids/didymos/",
    "link_text": "Explore the impact with NASA",
}
code = {
    "category": "Software",
    "headline": "Flight software you can open in a browser",
    "body": "Curious how engineers break spacecraft software into parts? Browse F Prime, NASA’s open-source framework, and start with its example applications.",
    "url": "https://github.com/nasa/fprime",
    "link_text": "Explore F Prime on GitHub",
}
proteins = {
    "headline": "What does a library of 200 million proteins look like?",
    "image": "proteins.png",
    "alt": "Colorful ribbon diagrams of folded proteins",
    "caption": "A selection of protein structures visualized by Google DeepMind.",
    "hook": "Start with a string of letters. Try folding it into one of these shapes.",
    "body": "Each letter stands for an amino acid. AlphaFold uses that sequence to predict how a protein folds in three dimensions. Researchers can search more than 200 million predictions in a public database.",
    "why": "A biologist can look up a likely shape before deciding which part of a protein to test in the lab.",
    "url": "https://deepmind.google/science/alphafold/",
    "link_text": "See how AlphaFold predicts a fold",
}
oxygen = {
    "headline": "This gold box made oxygen from Martian air",
    "image": "oxygen.jpeg",
    "alt": "Engineers lowering the gold MOXIE instrument into a rover",
    "caption": "MOXIE during installation on Perseverance. Photo by NASA/JPL-Caltech.",
    "hook": "How much oxygen did it make? Enough for a small dog for about ten hours.",
    "body": "Inside the Perseverance rover, MOXIE pulled carbon dioxide from the atmosphere and split off oxygen. The experiment produced 122 grams over its lifetime.",
    "why": "A larger system could make oxygen for a return rocket on Mars, saving the trouble of hauling it from Earth.",
    "url": "https://science.nasa.gov/mission/mars-2020-perseverance/science-instruments/",
    "link_text": "Hear MOXIE running on Mars",
}


def short(category, headline, body, source, url):
    return dict(category=category, headline=headline, body=body, source=source, url=url)


firefox = short("Privacy", "Firefox can translate a page without sending it away",
                "The translation runs on your device. Try it on a paragraph by selecting just the text you want.",
                "Mozilla", "https://support.mozilla.org/en-US/kb/website-translation")
whisper = short("AI", "What does 680,000 hours of audio teach a machine?",
                "OpenAI trained Whisper on multilingual recordings and released the speech recognition model for others to use.",
                "OpenAI", "https://openai.com/index/whisper/")
pixel = short("Repair", "A broken Pixel screen has a DIY route",
              "Google partnered with iFixit to sell genuine parts and published repair guidance for Pixel owners.",
              "Google", "https://blog.google/products-and-platforms/devices/pixel/pixel-phone-repair-update/")
pi = short("Hardware", "The computer is hiding under the keys",
           "The Raspberry Pi 500 packs a desktop computer into a keyboard. Plug in a display, power and a mouse to get started.",
           "Raspberry Pi", "https://www.raspberrypi.com/documentation/computers/keyboard-computers.html")
arm = short("Developer tools", "Does your build actually work on Arm?",
            "GitHub introduced hosted Arm machines for Linux and Windows so teams could test software directly on that architecture.",
            "GitHub", "https://github.blog/changelog/2024-06-03-actions-arm-based-linux-and-windows-runners-are-now-in-public-beta/")
issue = {
    "subject": "The Mars helicopter that earned a second job",
    "hook": "Good morning. A helicopter got a second job on Mars, an AI folded millions of proteins, and a camera sent back one last photo before a deliberate crash.",
    "sections": [
        {"title": "Robotics", "items": [mars, firefox, code]},
        {"title": "AI in science", "items": [proteins, whisper]},
        {"title": "Planetary defense", "items": [dart, pixel, arm]},
        {"title": "Hardware", "items": [oxygen, pi]},
    ],
    "question": "Add up all 72 Mars flights. Was Ingenuity airborne for minutes, hours or days?",
    "answer": "Hours. NASA logged more than two hours of flight time across nearly three years on Mars.",
    "closer": "If you could send one machine ahead of a Mars crew, would you pick a helicopter or a rover? Hit reply and tell us why.",
}

if __name__ == "__main__":
    with patch.dict(os.environ, SUBSCRIBE_URL="index.html#signup"):
        html = render(issue, "Tech highlights", preview=True)
    Path("docs/sample.html").write_text(html, encoding="utf-8")
