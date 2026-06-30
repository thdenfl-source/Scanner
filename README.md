# YouTube 다운로더

YouTube 링크를 붙여넣고 **최대 / 중간 / 최소 용량** 또는 **MP3**를 선택해 영상을
내려받는 웹 앱입니다.

> ⚠️ **왜 서버가 필요한가요?**
> YouTube는 보안 정책과 CORS 때문에 브라우저(프론트엔드)만으로는 영상을 다운로드할 수
> 없습니다. 그래서 이 앱은 [`yt-dlp`](https://github.com/yt-dlp/yt-dlp)를 사용하는
> 작은 Python(Flask) 서버가 실제 다운로드를 처리하고, 그 파일을 브라우저로 전달합니다.

## 다운로드 옵션

| 옵션 | 설명 | 형식 |
|------|------|------|
| 최대용량 | 최고 화질 영상+오디오 병합 | MP4 |
| 중간용량 | 최대 720p | MP4 |
| 최소용량 | 가장 낮은 화질 | MP4 |
| MP3 | 오디오만 추출 (192kbps) | MP3 |

## 사전 준비

1. **Python 3.9+**
2. **ffmpeg** — 화질 병합과 MP3 변환에 필요합니다.
   - macOS: `brew install ffmpeg`
   - Ubuntu/Debian: `sudo apt install ffmpeg`
   - Windows: <https://ffmpeg.org/download.html> 에서 받아 PATH에 추가

## 설치 및 실행

```bash
# (선택) 가상환경
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 의존성 설치
pip install -r requirements.txt

# 서버 실행
python app.py
```

실행 후 브라우저에서 <http://localhost:5000> 접속.

포트를 바꾸려면 `PORT` 환경변수를 사용하세요:

```bash
PORT=8080 python app.py
```

## 사용 방법

1. YouTube 링크를 입력하고 **정보 확인**을 누르면 제목/썸네일/길이를 보여줍니다.
2. 원하는 옵션(최대 / 중간 / 최소 / MP3)을 선택합니다.
3. **다운로드** 버튼을 누르면 서버가 처리한 뒤 파일이 내려받아집니다.
   - 화질이 높거나 영상이 길면 처리에 수십 초가 걸릴 수 있습니다.

## 구조

```
app.py              Flask 백엔드 (yt-dlp 호출, 파일 전송)
static/index.html   프론트엔드 (UI)
requirements.txt    Python 의존성
```

## 주의 / 면책

개인적으로 소유했거나 다운로드 권한이 있는 영상에만 사용하세요. 저작권이 있는 콘텐츠를
무단으로 내려받는 것은 YouTube 서비스 약관 및 저작권법에 위배될 수 있으며, 그에 대한
책임은 사용자에게 있습니다.
