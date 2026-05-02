# AEC + AI 도메인 GitHub 화제 트래커

## 목적
건축·엔지니어링·건설(AEC) 및 기계설비 분야에 AI를 접목한 GitHub 레포 중 현재 화제가 되고 있는 것들을 매일 한국어로 정리해주는 개인용 대시보드를 만든다.

## 도메인 범위
다음 6개 갈래를 모두 포함:
- 구조해석 + ML (FEA surrogate, 토폴로지 최적화 등)
- BIM + LLM (IFC 파싱, 도면/스펙 자동화 등)
- 생성형 설계 (Diffusion 기반 평면도 생성, 파라메트릭 자동화 등)
- 건설현장 컴퓨터비전 (안전 모니터링, 진행률 추적, 포인트 클라우드 등)
- HVAC/에너지 시뮬레이션 + RL
- 로보틱스/자동 시공/3D 프린팅 건축

## 후보 레포 수집 (시드 리스트 자동 생성)
다음 GitHub topic들의 상위 100~200개 레포를 모두 수집해서 합집합 만들기:
`bim`, `ifc`, `cad`, `revit`, `grasshopper3d`, `rhino3d`, `structural-engineering`, `finite-element-analysis`, `cfd`, `openfoam`, `hvac`, `building-energy`, `digital-twin`, `point-cloud`, `generative-design`, `parametric-design`, `construction`, `architecture`

이 풀을 다음 AI 키워드로 필터링 (README 또는 description에 매칭):
`ml`, `deep-learning`, `neural`, `llm`, `diffusion`, `reinforcement-learning`, `computer-vision`, `transformer`

별 50개 미만은 컷. 최종 후보는 300~800개 정도 예상.

## 데이터 수집 (매일 1회 cron)
GitHub GraphQL API로 후보 레포 각각에 대해 한 번에 다음 필드 수집:
- `stargazerCount`
- `issues(states: OPEN, last: 30)` — 코멘트, 참여자 정보 포함
- `pullRequests(last: 30)` — 코멘트, 참여자 정보 포함
- `defaultBranchRef.target.history(first: 1)` — 최근 커밋

날짜별 JSON 스냅샷으로 저장 (예: `snapshots/2026-05-01.json`).

## 화제도 점수 계산
어제 스냅샷과 오늘 스냅샷을 비교해 델타 계산:
- 별 증가량
- 이슈/PR 코멘트 증가량
- 고유 참여자 증가량

7일 및 30일 이동평균 기준 정규화 (작은 레포의 큰 변동도 포착되도록):

```
star_score = (오늘 별 증가) / (지난 30일 평균 일별 증가 + smoothing)
discussion_score = (오늘 코멘트·참여자 증가) / (지난 30일 평균 + smoothing)
final_score = 0.5 * star_score + 0.5 * discussion_score
```

smoothing 상수는 1~3 사이로 두기 (활동 없던 레포가 갑자기 뜰 때 분모 폭주 방지).

별과 논쟁의 가중치는 50:50.

## 카테고리 자동 분류
각 레포의 description + topics를 LLM에 넘겨 위 6개 갈래 중 하나로 라벨링. 한 번 라벨링한 결과는 캐싱해서 재호출 방지.

## 한국어 생성 (LLM)
**비용 절감을 위해 신규 진입 또는 점수 급상승한 레포에 대해서만 호출.** 한 번 생성한 결과는 캐싱.

각 레포에 대해 다음 3가지를 한국어로 생성:
1. **이 레포가 뭐 하는 건지** — 3줄 요약
2. **왜 지금 화제인지** — 1~2줄 (예: "별 +320, 평소 대비 8배. 이슈 #142에서 IFC 파싱 정확도 논쟁 진행 중")
3. **최근 hot 이슈/PR 제목** — 한국어로 번역

전문용어 처리 정책: BIM, IFC, FEA, HVAC 같은 원어는 그대로 유지. 첫 등장 시에만 괄호로 짧게 설명.

## 어뷰징 감지
별 매수 의심 패턴 플래그:
- 최근 별을 누른 계정들이 신생이거나 활동 이력 거의 없는 경우
- LLM이 화제 사유 생성할 때 이 패턴이 보이면 경고 표시

## 출력
정적 HTML 한 페이지로 생성. 구성:
- 6개 카테고리 탭
- 각 카드: 한국어 요약 → 화제 사유 → 별·코멘트 증가 수치 → 원본 레포 링크
- 일간 / 주간 / 월간 토글
- 점수 내림차순 정렬

## 기술 스택
- **언어**: Python
- **HTTP/GraphQL**: `httpx` + `gql`
- **스키마**: `pydantic`
- **저장소**: SQLite 단일 파일
- **LLM**: Claude API (캐싱 필수)
- **호스팅**: GitHub Actions cron + GitHub Pages (비용 0원)

## 주의사항
- AEC 도메인은 클로즈드 소스가 주류라 후보 풀이 생각보다 좁게 나올 수 있음. 정상.
- GitHub은 별 히스토리를 직접 제공하지 않으므로 매일 스냅샷 누적이 핵심. 첫 며칠은 비교 대상이 없으니 점수가 의미 없을 수 있음 — 30일 누적 후부터 정상 동작.
- API rate limit은 GraphQL이 REST보다 효율적이지만, 후보 1000개 가까워지면 페이지네이션 신경 써야 함.