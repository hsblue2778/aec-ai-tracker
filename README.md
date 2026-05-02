# AEC + AI GitHub 화제 트래커

매일 아침 GitHub에서 "건축·엔지니어링·건설(AEC) + AI" 분야의 인기 레포지토리를 자동으로 모아, 어제 대비 별·코멘트·참여자 증가량을 정규화한 화제도 점수로 정렬해 한국어 카드로 보여주는 정적 1페이지 대시보드.

## 도메인 갈래
- 구조해석 + ML
- BIM + LLM
- 생성형 설계
- 건설현장 컴퓨터비전
- HVAC/에너지 시뮬레이션 + RL
- 로보틱스/자동 시공/3D 프린팅 건축

---

## 처음 사용자를 위한 안내 (비전공자용)

### 1단계 — Python 설치 확인

이 프로그램은 Python 3.11 이상이 필요합니다. PowerShell이나 명령 프롬프트에서:

```
python --version
```

`Python 3.11.x` 이상이 나오면 통과. 안 나오면 https://www.python.org/downloads/ 에서 설치(설치 시 **"Add Python to PATH"** 체크박스 꼭 체크).

### 2단계 — GITHUB_TOKEN 발급받기

GitHub에서 자동으로 데이터를 가져오려면 **개인 액세스 토큰(Personal Access Token, PAT)**이 필요합니다.

1. https://github.com 에 로그인.
2. 우측 상단 본인 아바타 클릭 → **Settings**.
3. 왼쪽 사이드바 맨 아래 → **Developer settings**.
4. 왼쪽 → **Personal access tokens** → **Tokens (classic)**.
5. 우측 상단 **Generate new token** → **Generate new token (classic)** 선택.
6. 양식 작성:
   - **Note**: `aec-ai-tracker` (이름은 자유, 기억하기 쉬운 걸로)
   - **Expiration**: `90 days` 또는 `No expiration` (90일 추천 — 만료되면 다시 발급)
   - **Select scopes**: **`public_repo`** 한 개만 체크 (다른 건 체크하지 마세요)
7. 맨 아래 **Generate token** 클릭.
8. **`ghp_...`** 로 시작하는 긴 문자열이 화면에 표시됩니다. **이 화면을 닫으면 다시 볼 수 없으니** 바로 복사해두세요.

> **주의**: 이 토큰은 비밀번호와 같습니다. 절대 다른 사람과 공유하거나, 코드 안에 직접 적어 GitHub에 올리지 마세요. `.gitignore`에 `.env`가 들어가 있으니 `.env` 파일을 통해서만 사용하세요.

### 3단계 — ANTHROPIC_API_KEY 발급받기

한국어 요약과 카테고리 분류는 Claude AI가 수행합니다. API 키가 필요합니다.

1. https://console.anthropic.com 접속, 가입 또는 로그인.
2. 왼쪽 메뉴 → **API Keys** (또는 우측 상단 본인 아이콘 → **API Keys**).
3. **Create Key** 클릭.
4. 이름 입력 (예: `aec-ai-tracker`) → **Add**.
5. **`sk-ant-...`** 로 시작하는 긴 문자열이 표시됩니다. **이 화면을 닫으면 다시 볼 수 없으니** 바로 복사해두세요.
6. (필요 시) **Plans & Billing** 메뉴에서 사용량 결제 수단 등록. 신규 가입자는 보통 소액 무료 크레딧이 있습니다.

> 비용 안내: 카테고리 분류는 1회만 호출(캐시), 한국어 요약은 점수 급상승한 소수 레포에 대해서만 호출. 일일 비용은 보통 매우 낮습니다 (몇 백 원 이하).

### 4단계 — `.env` 파일 만들기

이 프로젝트 폴더(`C:\Users\user\Desktop\AI_Secretary\GITHUB_Trace`) 안에서:

1. `.env.example` 파일을 같은 폴더에 복사하고 이름을 **`.env`** 로 바꿉니다.
   - PowerShell: `Copy-Item .env.example .env`
   - 또는 윈도우 탐색기에서 `.env.example` 우클릭 → 복사 → 붙여넣기 → 이름 변경 → `.env`
2. `.env` 파일을 메모장으로 열고 두 줄을 본인 값으로 바꿉니다:

```
GITHUB_TOKEN=ghp_여기에_2단계에서_복사한_긴문자열_그대로
ANTHROPIC_API_KEY=sk-ant-여기에_3단계에서_복사한_긴문자열_그대로
```

**중요한 규칙**:
- `=` 양옆에 **공백을 넣지 마세요**. (예: `GITHUB_TOKEN = ghp_...` 는 X)
- 토큰을 **따옴표로 감싸지 마세요**. (예: `GITHUB_TOKEN="ghp_..."` 는 X)
- 토큰 뒤에 **추가 글자나 공백을 넣지 마세요**.
- 줄바꿈은 토큰 한 개당 한 번만.

올바른 예시:
```
GITHUB_TOKEN=ghp_AbCdEf1234567890aBcDeFgHiJkLmNoPqRsTuVwX
ANTHROPIC_API_KEY=sk-ant-api03-abcDEF123456_xyz789-AbCdEfGhIjKlMnOpQrStUvWxYz
```

### 5단계 — 의존 패키지 설치

PowerShell이나 명령 프롬프트에서 이 폴더로 이동한 뒤:

```
pip install -e .
```

설치가 끝나면:

```
tracker --help
```

명령어 목록이 나오면 준비 완료.

### 6단계 — 첫 실행

```
tracker seed
tracker daily
```

- `tracker seed`: GitHub에서 후보 레포 300~800개 수집 (5~10분).
- `tracker daily`: 오늘자 데이터 수집 → 점수 계산 → 카테고리 분류 → 한국어 요약 → HTML 생성 (5~30분).

끝나면 `output/index.html` 파일이 생깁니다. 더블클릭하면 브라우저로 열립니다.

---

## 일상 사용

### 매일 아침 결과 보기

수동으로 매일 한 번 실행:

```
tracker daily
```

또는 GitHub Actions로 자동화 (아래 "자동화" 섹션 참고).

### 단계별로 따로 실행하고 싶을 때

```
tracker seed       # 후보 레포 수집/갱신 (보통 1~2주에 한 번이면 충분)
tracker snapshot   # 오늘 데이터 수집
tracker score      # 점수 계산
tracker classify   # 미분류 레포 카테고리 분류 (Haiku)
tracker summarize  # 한국어 요약 (Haiku, 신규/급상승만)
tracker abuse      # 별 매수 의심 검사 (급증 레포만)
tracker render     # HTML 생성
```

---

## 노트북 자동 실행 + 폰에서 보기 (추천 운영 방식)

매일 같은 시간에 노트북이 자동으로 실행 → 결과를 GitHub Pages에 올림 → 폰에서 공개 URL로 접속.

### 1) GitHub 레포 만들고 코드 푸시 (1회, 약 10분)

1. https://github.com/new → 이름 `aec-ai-tracker` (자유) → **Public** → Create.
2. PowerShell에서 이 폴더 안으로 이동한 후:
   ```
   git init
   git add .
   git commit -m "initial"
   git branch -M main
   git remote add origin https://github.com/<본인이름>/aec-ai-tracker.git
   git push -u origin main
   ```
   (`<본인이름>`만 본인 GitHub 아이디로 바꾸세요.)

### 2) GitHub Pages 활성화 (1회, 1분)

1. 레포 페이지 → **Settings** → 좌측 **Pages**.
2. **Source**: `Deploy from a branch`.
3. **Branch**: `gh-pages` / `(root)` 선택 → **Save**.
   (gh-pages 브랜치가 아직 없어서 경고 떠도 무시 OK. 첫 자동 publish 후 인식됨.)

### 3) 작업 스케줄러 등록 (1회, 3분)

**관리자 권한 PowerShell**을 열고:

```
cd C:\Users\user\Desktop\AI_Secretary\GITHUB_Trace
powershell -ExecutionPolicy Bypass -File scripts\setup-task.ps1
```

`Registered scheduled task: AEC-AI-Tracker-Daily` 가 출력되면 등록 완료.

### 4) 첫 실행으로 확인

```
Start-ScheduledTask -TaskName 'AEC-AI-Tracker-Daily'
```

또는 윈도우 검색 → "작업 스케줄러" → 라이브러리에서 `AEC-AI-Tracker-Daily` 우클릭 → "실행".

5~20분 뒤 (첫 실행이면 길게 걸림) GitHub Pages가 갱신됩니다.

### 5) 폰에서 보기

URL: `https://<본인이름>.github.io/aec-ai-tracker/`

(첫 활성화는 1~2분 더 걸릴 수 있음.) 폰 브라우저에서 열고, **공유 → 홈 화면에 추가**하면 앱처럼 사용 가능.

### 동작 규칙

- 매일 **07:00 KST**에 작업 스케줄러가 깨어나서:
  1. `tracker daily` 실행 (수집 → 점수 → 분류 → 요약 → HTML)
  2. `output/`을 `gh-pages` 브랜치로 푸시
  3. 1~2분 후 GitHub Pages가 폰에서 보이는 사이트를 갱신
- 노트북이 꺼져 있었으면 다시 켜졌을 때 한 번 따라잡아 실행.
- 결과 로그는 `logs/YYYY-MM-DD.log`에 저장. 실패 시 그 파일을 보면 됨.

### 작업 제거하고 싶을 때

```
Unregister-ScheduledTask -TaskName 'AEC-AI-Tracker-Daily' -Confirm:$false
```

---

## 옛날 방식: GitHub Actions로 클라우드에서 자동화 (선택사항)

노트북을 안 쓰고 GitHub 클라우드에서 돌리고 싶다면:

1. 레포에 코드 푸시.
2. **Settings → Secrets and variables → Actions** → **New repository secret** → `ANTHROPIC_API_KEY` 등록.
3. `.github/workflows/daily.yml`의 `# schedule:` 주석 해제.
4. **Settings → Pages**에서 `gh-pages` 브랜치 → `/(root)` 게시.

> 노트북 방식과 동시에 활성화하면 중복 실행되니 둘 중 하나만 켜세요.

---

## 데이터 위치

- `data/tracker.db` — SQLite 정본 (gitignore).
- `snapshots/{YYYY-MM-DD}.json` — 일별 GraphQL 응답 원본 (gitignore).
- `output/index.html` — 최종 산출물.

## 첫 30일 동안

별 증가량은 어제와 비교해야 의미가 생깁니다. 명세상 30일 이동평균 기반 정규화이므로 **첫 며칠은 점수가 없거나 의미 없음** (`insufficient_data` 플래그). 30일 누적 후부터 정상 동작합니다.
