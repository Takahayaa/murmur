# Third-party notices

## OpenWhispr

Parts of Murmur are ported from OpenWhispr (https://github.com/OpenWhispr/openwhispr):

- `murmur/appcontext.py`: the app/site lists and matching rules that sort the active window into personal chat, work chat or email (from `src/helpers/toneAppCategories.js`)
- `murmur/formatter.py`: the tone styles (formal / casual / very casual) and email layout rules are modelled on OpenWhispr's tone definitions (`src/config/prompts/toneStyle.ts`)
- the no-speech segment thresholds and the trailing-space-after-paste rule (from `src/helpers/noSpeechSegments.js` and `src/helpers/smartSpacing.js`)
- the choice of LiquidAI LFM2.5-350M as the small cleanup model (from `model-registry/registry/local-gguf.json`)

```
MIT License

Copyright (c) 2024 OpenWhispr Team

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
