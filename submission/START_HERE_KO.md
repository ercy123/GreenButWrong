# GreenButWrong 실행·제출 가이드

아이디어명은 **GreenButWrong**으로 확정했습니다. 핵심 문장은 **All tasks passed. Yesterday's revenue is still wrong.**입니다. 기존 BatchRescue 자료의 승인·실행·검증 흐름을 참고해, 실제 Airflow 성공 상태 뒤에 숨은 데이터 오류를 복구하는 프로젝트로 구현했습니다. 원본 자료는 변경하지 않았습니다.

## 현재 준비된 것

- 실제 Airflow 3.4.0 + PostgreSQL 17 환경과 3단계 DAG
- 업무일자 오류, 재시도 중복, 늦은 원천 도착의 3개 사례
- 조사 근거, 수정 범위, 승인·거절, 실제 복구, 고정 검증, 실행 기록을 보여주는 로컬 화면
- 실제 SIE 재순위화·도구 호출 계획 모델을 거쳐 Airflow와 PostgreSQL에서 복구한 실측 증거
- 실제 SIE 복구 3/3, 사례별 최종 검사 9개 통과, SIE 요청 12회 성공(재순위화 3회 + 채팅 9회)
- 영문 제출 문안, 시연 대본, 검증 보고서, 실제 측정값을 설명하는 영상

**실제 SIE 검증은 완료했고, 주최 측 제출은 아직 하지 않았습니다.** 주 증거는 `evidence/live-airflow.json`입니다. 세 사례의 조사·복구·재실행을 포함한 실제 처리 시간은 각각 37.32초, 35.83초, 27.99초입니다. 주문과 장애는 합성 데이터이며, Airflow 실행·DB 변경·SIE 호출은 실제입니다. 공개 저장소 [ercy123/GreenButWrong](https://github.com/ercy123/GreenButWrong)에 코드·영상·PDF·검증 로그를 함께 제공합니다. 실제 제출 폼의 최종 접수 확인이 남아 있습니다.

동일 조건의 실제 SIE 비교 실험도 6회 모두 끝났습니다. 카탈로그 순서와 SIE 재순위화 모두 3/3 복구했습니다. 평균 진단 시간은 각각 18.81초와 21.23초, 세 사례의 채팅 입력 토큰 합계는 29,951개와 30,077개였습니다. **이번 표본에서는 재순위화의 정확도 향상이나 입력 토큰 절약이 나타나지 않았습니다.** 카탈로그의 첫 세 문서에 이미 세 사례의 관련 지침이 모두 있고, 사례·변형별 한 번만 실행했으므로 일반적인 성능 비교로 확대하지 않습니다. 재순위화 API의 토큰 사용량은 반환되지 않아 위 수치는 전체 추론 비용이 아닙니다.

## 1. 화면 열기

프로젝트 폴더는 현재 `batchrescue`이며, 제품 이름은 모든 제출 자료에서 `GreenButWrong`입니다.

Docker Desktop이 실행 중이면 PowerShell에서:

```powershell
docker compose up -d --build
.\.venv\Scripts\python.exe app.py --doctor --airflow
.\start.cmd
```

- 복구 화면: http://127.0.0.1:8765
- Airflow: http://127.0.0.1:18080
- 실험용 Airflow 로그인: `admin` / `greenbutwrong-demo`

새 PC에서는 먼저 Python 3.12+로 `.venv`를 만들고 `requirements.txt`를 설치합니다. README에 전체 명령이 있습니다. 설치가 어려우면 `start-local.cmd`로 Python/SQLite 리허설을 실행할 수 있습니다.

화면에서 사례 선택 → Investigate → 근거와 날짜 확인 → Approve this repair → Verified 순서로 진행합니다. `Test destructive-action refusal`은 전체 삭제 요청을 차단하고 변경 전후 해시를 보여줍니다.

## 2. SIE 실호출 재현

현재 작업 환경에서는 실제 키로 세 사례를 검증했습니다. 다른 PC에서 재현할 때는 `batchrescue/.env`의 `SIE_API_KEY=` 뒤에 본인의 추론 키를 로컬에서 넣습니다. 키를 채팅·README·공개 저장소에 붙여넣지 않습니다. `.env`는 Git과 제출 ZIP에서 제외됩니다.

앱을 재시작한 다음 화면에서 `Live SIE agent`를 선택하거나:

```powershell
.\.venv\Scripts\python.exe app.py --live --airflow
```

각 사례에서 출력된 수정 범위를 확인하고 `yes`를 입력합니다. 실제 모델이 잘못된 계획을 내면 검증 실패를 그대로 남깁니다. 성공한 것처럼 숫자를 바꾸지 않습니다. 성공 결과는 `submission/evidence/live-airflow.json`에 저장됩니다.

저장된 주 증거에는 **실제 SIE 요청 메타데이터 + 세 사례의 최종 데이터 검증 + 실제 Airflow 실행 ID**가 모두 들어 있습니다. 요청 메타데이터에는 키를 보관하지 않습니다. 비교 실험은 `evidence/ablation.json`의 측정값만 사용하며, 세 사례의 성공을 일반적인 정확도나 성능 향상으로 확대하지 않습니다.

## 3. 제출 자료 확인

| 파일 | 쓰임 |
| --- | --- |
| `SUBMISSION_EN.md` | 실제 제출 폼 문항에 맞춰 복사할 영문 답변 |
| `DEMO_SCRIPT.md` | 약 4분 실제 화면 시연 대본 |
| `GreenButWrong_Evidence.pdf` | 실측값·구조·한계를 정리한 심사용 보고서 |
| `GreenButWrong_Evidence_Walkthrough.mp4` | 실제 JSON 증거를 재생하는 설명 영상; 화면 녹화나 실시간 SIE 시연은 아님 |
| `evidence/live-airflow.json` | 실제 SIE·Airflow·PostgreSQL 3개 사례의 주 증거 |
| `evidence/ablation.json` | 동일 조건의 카탈로그 순서와 SIE 재순위화 비교 원자료 |
| `evidence/rehearsal-airflow.json` | 별도 보관한 결정론적 Airflow·PostgreSQL 리허설 원자료 |
| `READINESS.md` | 공식 요구사항과 현재 증거의 대응표 |

PDF와 영상은 저장된 실제 SIE 결과를 설명하는 **측정 증거 재생본**으로 사용합니다. 실시간 추론 장면이나 실제 브라우저 화면 녹화로 소개하지 않습니다. 사용자 요청으로 컴퓨터 제어가 중단되어 브라우저 화면의 시각 검수는 완료하지 않았습니다. HTTP 동작 검증과 화면 시각 검수는 구분합니다.

## 4. 공개 저장소와 영상

코드는 MIT 라이선스이며 README 첫 네 줄과 필수 재게시 허용 문구를 넣었습니다. [공개 저장소](https://github.com/ercy123/GreenButWrong)에 소스와 제출 자료를 함께 제공합니다.

다른 새 저장소에 별도로 게시할 경우, GitHub CLI가 인증된 환경에서 다음 스크립트를 사용할 수 있습니다:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\publish.ps1 -Repository ercy123/GreenButWrong
```

실행 정책 허용은 이 자식 프로세스에만 적용되며 PC의 영구 설정은 바꾸지 않습니다. 스크립트는 게시 대상 파일과 비밀키 제외를 검사하고 일반 push를 수행합니다. 기존 원격 브랜치를 강제로 덮어쓰지 않습니다. ZIP에서 시작한다면 먼저 `git init`, 변경 검토, `git add .`, `git commit`으로 로컬 저장소를 만들어야 합니다. 게시 뒤에는 실제 원격 저장소에서 README와 소스가 보이는지 확인합니다.

영상의 저장소 경로는 [GreenButWrong_Evidence_Walkthrough.mp4](https://github.com/ercy123/GreenButWrong/blob/main/submission/GreenButWrong_Evidence_Walkthrough.mp4)입니다. 이 링크를 제출 폼에 입력할 수 있습니다. 특정 영상 플랫폼만 허용하는 폼이라면 같은 MP4를 해당 플랫폼에 업로드하세요. 현재 영상은 **저장된 실제 SIE 측정 증거를 재생하는 설명본**입니다. 새로운 화면 녹화가 필요하다면 대본에 따라 Live SIE 모드를 촬영합니다.

## 5. 최종 접수

이미 참가 등록은 완료한 상태입니다. 참가 등록과 결과물 접수는 별개입니다.

공식 세부 과제집은 12월 7일 제출을 명시하고 행사 페이지에는 다른 일정이 있습니다. 2026년 12월 8일 한국시간 기준, 최종 접수 가능 여부와 시간대는 확정하지 못했습니다. 등록 계정으로 받은 주최 측의 제출 공지에서 최종 링크를 확인해야 합니다. 연장되었다고 가정하지 않습니다.

저장소 URL, 영상 URL, 본인 등록 정보, 영문 문안을 실제 폼에 입력하고 접수 확인 화면이나 확인 메일을 보관하세요. 이 작업에서는 외부 폼 제출이나 주최 측 메시지 전송을 하지 않았습니다.
