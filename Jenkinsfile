pipeline {
    agent none

    options {
        gitLabConnection('gitlab')
    }

    stages {

        stage('Debug') {
                    agent { label 'ec2-agent' }
                    steps {
                        updateGitlabCommitStatus name: 'jenkins', state: 'pending'
                        sh '''
                            echo "GIT_BRANCH=$GIT_BRANCH"
                            echo "gitlabSourceBranch=$gitlabSourceBranch"
                        '''
              }
        }

        // MR 생성/업데이트 시 AI 평가 회귀 게이트 (WS6).
        // 현재 agent (ec2-agent)에는 GPU/CUDA가 없으므로 기본은 비활성 —
        // GPU runner가 합류하면 `when {}` 절을 켜면 된다.
        // 실행 시: AI/scripts/regression_check.py가 golden 매니페스트의
        // 20개 카나리 utterance에 G2P → ASR → 진단 → 피드백을 돌려
        // 메트릭 4종을 출력 + 가장 핵심 두 게이트가 활성이면 실패 시 비-0
        // 종료. record-only 모드(기본)는 측정만 하고 머지를 막지 않는다.
        // 자세한 메트릭 정의: AI/scripts/eval_golden.py.
        stage('CI - AI Regression (record-only)') {
            agent { label 'ec2-agent' }
            when {
                // disabled until a GPU-capable Jenkins agent is online — see
                // WS6 plan §"CI 회귀 게이트". Flip `expression { false }` to
                // `changeRequest()` once the agent has uv + ASR checkpoint.
                expression { false }
            }
            steps {
                sh '''
                    cd /home/ubuntu/jenkins/workspace/barnbarm_pipeline/AI
                    # uv가 설치되어 있어야 함. 설치 명령은 환경에 맞춰 추가.
                    # PyTorch / 체크포인트는 캐시 디스크에서 mount되는 것을 전제.
                    make regression || (echo "AI regression canary failed (record-only)"; true)
                '''
            }
        }

        // MR 생성/업데이트 또는 develop push 시 빌드 (CI)
        stage('CI - Build') {
            agent { label 'ec2-agent' }
            when {
                anyOf {
                    changeRequest()
                    expression { env.gitlabSourceBranch == 'develop' }
                    triggeredBy 'UserIdCause'
                }
                beforeAgent true
            }
            steps {
                withCredentials([file(credentialsId: 'deploy_env_main_api', variable: 'ENV_FILE')]) {
                    sh '''
                        cd /home/ubuntu/jenkins/workspace/barnbarm_pipeline
                        rm -f Infra/main_api/.env
                        cp $ENV_FILE Infra/main_api/.env
                        sed -i 's/\\r$//' Infra/main_api/.env
                        cd Infra/main_api
                        docker compose build
                    '''
                }
            }
            post {
                always {
                    sh 'rm -f /home/ubuntu/jenkins/workspace/barnbarm_pipeline/Infra/main_api/.env'
                }
            }
        }

        // develop push/merge 시 배포 (CD)
        stage('CD - Deploy') {
            when {
                anyOf {
                    expression { env.gitlabSourceBranch == 'develop' }
                    triggeredBy 'UserIdCause'
                }
                beforeAgent true
            }
            parallel {
                stage('CD - Deploy (Main API)') {
                    agent { label 'ec2-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env_main_api', variable: 'ENV_FILE'),
                            file(credentialsId: 'nginx_htpasswd', variable: 'HTPASSWD_FILE'),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/ubuntu/deploy/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                # parallel CD stages 가 같은 워크트리에서 동시 fetch 시
                                # `cannot lock ref ... unable to update local ref` 발생.
                                # 5회 retry 후 실패해도 다른 stage 가 이미 갱신했을 가능성이 커서 무시 — reset --hard 가 동기화.
                                for i in 1 2 3 4 5; do git fetch origin develop && break; sleep 3; done
                                git reset --hard origin/develop
                                rm -f Infra/main_api/.env
                                cp $ENV_FILE Infra/main_api/.env
                                sed -i 's/\\r$//' Infra/main_api/.env
                                rm -f Infra/main_api/nginx/.htpasswd
                                cp $HTPASSWD_FILE Infra/main_api/nginx/.htpasswd
                                chmod 644 Infra/main_api/nginx/.htpasswd
                                cd Infra/main_api
                                docker compose up -d --build --force-recreate
                            '''
                        }
                    }
                    post {
                        always {
                            sh '''
                                rm -f /home/ubuntu/deploy/S14P31A302/Infra/main_api/.env
                                rm -f /home/ubuntu/deploy/S14P31A302/Infra/main_api/nginx/.htpasswd
                            '''
                        }
                    }
                }
                stage('CD - Deploy (Kafka)') {
                    agent { label 'gcp-kafka-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env_kafka', variable: 'ENV_FILE'),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/kafka/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                # parallel CD stages 가 같은 워크트리에서 동시 fetch 시
                                # `cannot lock ref ... unable to update local ref` 발생.
                                # 5회 retry 후 실패해도 다른 stage 가 이미 갱신했을 가능성이 커서 무시 — reset --hard 가 동기화.
                                for i in 1 2 3 4 5; do git fetch origin develop && break; sleep 3; done
                                git reset --hard origin/develop
                                rm -f Infra/kafka/.env
                                cp $ENV_FILE Infra/kafka/.env
                                sed -i 's/\\r$//' Infra/kafka/.env
                                cd Infra/kafka
                                docker compose up -d --build --force-recreate
                            '''
                        }
                    }
                    post {
                        always {
                            sh 'rm -f /home/kafka/S14P31A302/Infra/kafka/.env'
                        }
                    }
                }

                stage('CD - Deploy (Monitoring)') {
                    agent { label 'gcp-monitoring-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env_monitoring', variable: 'ENV_FILE'),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/monitoring/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                # parallel CD stages 가 같은 워크트리에서 동시 fetch 시
                                # `cannot lock ref ... unable to update local ref` 발생.
                                # 5회 retry 후 실패해도 다른 stage 가 이미 갱신했을 가능성이 커서 무시 — reset --hard 가 동기화.
                                for i in 1 2 3 4 5; do git fetch origin develop && break; sleep 3; done
                                git reset --hard origin/develop
                                rm -f Infra/monitoring/.env
                                cp $ENV_FILE Infra/monitoring/.env
                                sed -i 's/\\r$//' Infra/monitoring/.env
                                cd Infra/monitoring
                                docker compose up -d --force-recreate
                            '''
                        }
                    }
                    post {
                        always {
                            sh 'rm -f /home/monitoring/S14P31A302/Infra/monitoring/.env'
                        }
                    }
                }

                // Build the RunPod-hosted worker images, push to Docker Hub,
                // then call Infra/runpod/deploy.py via RunPod SDK to rotate
                // the Pod (idempotent: no-op if image tag unchanged, otherwise
                // stop + terminate + create new). The Pod itself has no Jenkins
                // agent — everything happens from this ec2-agent.
                //
                // Credential convention follows main_api / kafka / monitoring
                // stages: one `deploy_env_*` file credential per service holds
                // the .env. Docker Hub stays as a separate usernamePassword
                // because Jenkins has first-class handling for that type.
                // speech-worker Pod: wav2vec2 phoneme ASR + scoring + feedback.
                // Pod 식별값(POD_NAME, POD_CONTAINER_DISK_GB)은 stage가 직접 export,
                // 공통 자격(RUNPOD_API_KEY/HF_TOKEN/KAFKA_BOOTSTRAP_SERVERS)은
                // 공유 file credential `deploy_env_runpod`에서.
                stage('CD - Build & Deploy (speech-worker)') {
                    agent { label 'ec2-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env_runpod', variable: 'ENV_FILE'),
                            usernamePassword(
                                credentialsId: 'dockerhub-credentials',
                                usernameVariable: 'DH_USER',
                                passwordVariable: 'DH_PASS'
                            ),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/ubuntu/deploy/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                # parallel CD stages 가 같은 워크트리에서 동시 fetch 시
                                # `cannot lock ref ... unable to update local ref` 발생.
                                # 5회 retry 후 실패해도 다른 stage 가 이미 갱신했을 가능성이 커서 무시 — reset --hard 가 동기화.
                                for i in 1 2 3 4 5; do git fetch origin develop && break; sleep 3; done
                                git reset --hard origin/develop

                                # 공유 .env: RUNPOD_API_KEY, HF_TOKEN, KAFKA_BOOTSTRAP_SERVERS
                                # (+ 선택적 HF_GEMMA_REPO_ID / HF_REVISION; speech 빌드는 무시).
                                set -a
                                . "$ENV_FILE"
                                # Pod 식별값은 stage 고유. .env에 두면 두 stage가 충돌.
                                POD_NAME=bareun-speech-worker
                                POD_CONTAINER_DISK_GB=20
                                set +a

                                IMAGE=$DH_USER/bareun-speech-worker
                                IMAGE_TAG=$IMAGE:$GIT_COMMIT

                                # ---- isolated docker config (parallel stage race 회피) ----
                                # speech / conversation 두 stage 가 같은 ec2-agent + 같은
                                # docker daemon 을 공유하므로 글로벌 ~/.docker/config.json 이
                                # docker logout 한 쪽 영향을 다른 쪽에 전파해
                                # `insufficient_scope: authorization failed` 가 발생한다.
                                # DOCKER_CONFIG 로 stage 별 격리.
                                export DOCKER_CONFIG=/tmp/dockercfg-speech-${BUILD_NUMBER}
                                mkdir -p "$DOCKER_CONFIG"

                                # ---- buildx sanity + builder context (Track R) ----
                                # ec2-agent 에 buildx 가 없으면 즉시 실패 (cache mount /
                                # registry cache 가 buildx 전제). bareun-builder 는 멱등
                                # 보장: parallel speech/whisper/conversation stage 가 동시에
                                # `ls -> create` race 에 빠질 수 있어서 create 실패를 무시
                                # 하고, 그 다음 `use` 가 성공하는지로 최종 확인.
                                docker buildx version || { echo "buildx unavailable"; exit 1; }
                                docker buildx create --name bareun-builder --bootstrap 2>/dev/null || true
                                docker buildx use bareun-builder

                                # ---- build + push (retry 3 회) ----
                                # Track R: docker build → docker buildx build.
                                # `--cache-from/to=type=registry,...:buildcache` 로 ec2-agent
                                # local cache 가 prune 돼도 Docker Hub 의 `buildcache` tag 에서
                                # 다음 빌드가 layer 를 회수. `mode=max` 는 multi-stage 모든
                                # 중간 layer 까지 push (final layer 만 보내는 mode=min 보다 hit
                                # 비율이 훨씬 높다).
                                #
                                # `--push` 로 빌더에서 레지스트리로 layer 를 직접 올린다.
                                # 과거 `--load` + `docker push` 는 docker-container 드라이버에서
                                # 이미지 전체를 OCI 포맷으로 직렬화(`exporting to oci image
                                # format`)해 데몬에 적재 → 다시 push 로 통째로 업로드해서, cache
                                # hit (변경 없음) 라도 이미지 크기에 비례한 시간이 매 빌드 소요됐다.
                                # RunPod 은 레지스트리에서 pull 하므로 local 적재본은 쓰이지 않아
                                # 순수 낭비였다. `--push` 는 OCI export 단계를 없애고 레지스트리에
                                # 이미 있는 layer 는 업로드를 건너뛴다. 빌드 자체를 retry 로 감싼다
                                # (cache 덕분에 재시도도 빠름).
                                echo "$DH_PASS" | docker login -u "$DH_USER" --password-stdin
                                n=0
                                until docker buildx build \
                                    --build-arg HF_TOKEN="$HF_TOKEN" \
                                    --cache-from=type=registry,ref=$IMAGE:buildcache \
                                    --cache-to=type=registry,ref=$IMAGE:buildcache,mode=max \
                                    --push \
                                    -t "$IMAGE_TAG" \
                                    -t "$IMAGE:latest" \
                                    -f BE/speech-worker/Dockerfile \
                                    . ; do
                                    n=$((n + 1))
                                    [ "$n" -ge 3 ] && { echo "[speech] buildx --push 3회 실패"; exit 1; }
                                    echo "[speech] buildx --push attempt $n failed, retry in 5s"
                                    sleep 5
                                done
                                docker logout
                                rm -rf "$DOCKER_CONFIG"

                                # ---- rotate RunPod Pod via SDK ----
                                # `--respect-hours`로 운영 시간(KST 9~19) 외에
                                # Pod이 없으면 생성 건너뜀.
                                cd Infra/runpod
                                python3 -m venv .venv
                                . .venv/bin/activate
                                pip install --quiet runpod
                                python deploy.py create \
                                    --image "$IMAGE_TAG" \
                                    --respect-hours
                            '''
                        }
                    }
                }

                // whisper-worker Pod (Track K + Track Q): Korean conversation STT —
                // transformers Whisper + PyTorch CUDA, Kafka transport. ai-service 는
                // EC2 main_api 에 CPU 로 남고, STT 만 별도 RunPod GPU Pod 으로 분리해
                // latency / cost / failure isolation 을 분리.
                //
                // Track Q (2026-05-19): HTTP/WS → Kafka 전환. RunPod Pod ID 변경 시
                // 마다 WHISPER_WORKER_URL 을 갱신해야 했던 운영 부담 제거. deploy.py
                // 가 빈 문자열 ports (Kafka outbound 만) 로 Pod 생성. KAFKA_BOOTSTRAP_SERVERS
                // 는 deploy_env_runpod 의 공통 .env 가 그대로 전달.
                //
                // 같은 deploy_env_runpod 자격 (RUNPOD_API_KEY/HF_TOKEN/KAFKA_BOOTSTRAP_SERVERS)
                // 사용, Pod 식별값 (POD_NAME=bareun-whisper-worker, disk 30GB) 은 stage 가 export.
                stage('CD - Build & Deploy (whisper-worker)') {
                    agent { label 'ec2-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env_runpod', variable: 'ENV_FILE'),
                            usernamePassword(
                                credentialsId: 'dockerhub-credentials',
                                usernameVariable: 'DH_USER',
                                passwordVariable: 'DH_PASS'
                            ),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/ubuntu/deploy/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                # parallel CD stages 가 같은 워크트리에서 동시 fetch 시
                                # `cannot lock ref ... unable to update local ref` 발생.
                                # 5회 retry 후 실패해도 다른 stage 가 이미 갱신했을 가능성이 커서 무시 — reset --hard 가 동기화.
                                for i in 1 2 3 4 5; do git fetch origin develop && break; sleep 3; done
                                git reset --hard origin/develop

                                set -a
                                . "$ENV_FILE"
                                # Pod 식별값 — speech / conversation stage 와 다른 값.
                                POD_NAME=bareun-whisper-worker
                                # transformers + torch + cudnn runtime + whisper-large-v3-turbo
                                # bake (~1.6GB) + deps (~3GB) + 여유 = ~10GB. 30GB 로 안전 마진.
                                POD_CONTAINER_DISK_GB=30
                                # 모델: OpenAI 공식 large-v3-turbo (FP16 ~1.6GB, L4 24GB 여유 충분).
                                # large-v3 대비 2x 빠르며 정확도는 거의 동일.
                                # .env 의 WHISPER_MODEL_ID 로 override 가능.
                                : "${WHISPER_MODEL_ID:=openai/whisper-large-v3-turbo}"
                                set +a

                                IMAGE=$DH_USER/bareun-whisper-worker
                                IMAGE_TAG=$IMAGE:$GIT_COMMIT

                                # ---- isolated docker config (parallel stage race 회피) ----
                                # speech / conversation / whisper 세 stage 가 같은 ec2-agent +
                                # 같은 docker daemon 을 공유하므로 글로벌 ~/.docker/config.json
                                # 이 다른 stage 의 docker logout 영향을 받아
                                # `insufficient_scope: authorization failed` 가 발생한다.
                                # DOCKER_CONFIG 로 stage 별 격리.
                                export DOCKER_CONFIG=/tmp/dockercfg-whisper-${BUILD_NUMBER}
                                mkdir -p "$DOCKER_CONFIG"

                                # ---- buildx sanity + builder context (Track R) ----
                                # speech-worker stage 와 같은 패턴. bareun-builder 가 이미
                                # 다른 parallel stage 에서 생성됐을 수 있으니 create 실패는
                                # swallow — `use` 의 성공으로 최종 확인.
                                docker buildx version || { echo "buildx unavailable"; exit 1; }
                                docker buildx create --name bareun-builder --bootstrap 2>/dev/null || true
                                docker buildx use bareun-builder

                                # ---- build + push (retry 3 회) ----
                                # WHISPER_MODEL_ID build-arg 로 이미지에 모델 snapshot 을 bake.
                                # public 변종(openai/whisper-large-v3-turbo)은 HF_TOKEN 없이 가능하나,
                                # gated KO fine-tune 으로 전환 시 deploy_env_runpod 의 HF_TOKEN
                                # 이 그대로 전달돼 동작.
                                # Track R: docker buildx + registry cache (mode=max) — Whisper
                                # FP16 (~1.6GB) HF download layer 가 다음 빌드에서 hit.
                                # `--push`: 빌더에서 레지스트리로 직접 올려 OCI local export
                                # (`exporting to oci image format`) 단계를 제거. 자세한 근거는
                                # speech-worker stage 주석 참고.
                                echo "$DH_PASS" | docker login -u "$DH_USER" --password-stdin
                                n=0
                                until docker buildx build \
                                    --build-arg HF_TOKEN="$HF_TOKEN" \
                                    --build-arg WHISPER_MODEL_ID="$WHISPER_MODEL_ID" \
                                    --cache-from=type=registry,ref=$IMAGE:buildcache \
                                    --cache-to=type=registry,ref=$IMAGE:buildcache,mode=max \
                                    --push \
                                    -t "$IMAGE_TAG" \
                                    -t "$IMAGE:latest" \
                                    -f BE/whisper-worker/Dockerfile \
                                    . ; do
                                    n=$((n + 1))
                                    [ "$n" -ge 3 ] && { echo "[whisper] buildx --push 3회 실패"; exit 1; }
                                    echo "[whisper] buildx --push attempt $n failed, retry in 5s"
                                    sleep 5
                                done
                                docker logout
                                rm -rf "$DOCKER_CONFIG"

                                # ---- rotate RunPod Pod via SDK ----
                                cd Infra/runpod
                                python3 -m venv .venv
                                . .venv/bin/activate
                                pip install --quiet runpod
                                python deploy.py create \
                                    --image "$IMAGE_TAG" \
                                    --respect-hours
                            '''
                        }
                    }
                }

                // conversation-worker Pod: vLLM + Gemma 4 E4B-it (safetensors).
                // 같은 공유 .env를 사용하지만 POD_NAME / 디스크 크기 / Gemma 빌드
                // 인자를 stage가 직접 셋팅하므로 speech Pod과 분리됨.
                stage('CD - Build & Deploy (conversation-worker)') {
                    agent { label 'ec2-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env_runpod', variable: 'ENV_FILE'),
                            usernamePassword(
                                credentialsId: 'dockerhub-credentials',
                                usernameVariable: 'DH_USER',
                                passwordVariable: 'DH_PASS'
                            ),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/ubuntu/deploy/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                # parallel CD stages 가 같은 워크트리에서 동시 fetch 시
                                # `cannot lock ref ... unable to update local ref` 발생.
                                # 5회 retry 후 실패해도 다른 stage 가 이미 갱신했을 가능성이 커서 무시 — reset --hard 가 동기화.
                                for i in 1 2 3 4 5; do git fetch origin develop && break; sleep 3; done
                                git reset --hard origin/develop

                                set -a
                                . "$ENV_FILE"
                                # Pod 식별값 — speech stage와 다른 값.
                                POD_NAME=bareun-conversation-worker
                                # llama.cpp:server-cuda(~3GB) + deps(~500MB) + GGUF(~4GB).
                                POD_CONTAINER_DISK_GB=30
                                set +a

                                IMAGE=$DH_USER/bareun-conversation-worker
                                IMAGE_TAG=$IMAGE:$GIT_COMMIT

                                # ---- isolated docker config (parallel stage race 회피) ----
                                # speech stage 의 docker logout 이 글로벌 자격을 회수해
                                # conversation push 도중 `insufficient_scope` 가 발생.
                                # DOCKER_CONFIG 로 stage 별 격리.
                                export DOCKER_CONFIG=/tmp/dockercfg-conversation-${BUILD_NUMBER}
                                mkdir -p "$DOCKER_CONFIG"

                                # ---- buildx sanity + builder context (Track R) ----
                                # speech / whisper stage 와 같은 패턴. parallel race 에서
                                # create 실패는 무시 (다른 stage 가 이미 생성), use 가 성공해야 진행.
                                docker buildx version || { echo "buildx unavailable"; exit 1; }
                                docker buildx create --name bareun-builder --bootstrap 2>/dev/null || true
                                docker buildx use bareun-builder

                                # ---- pre-build guard: non-instruct Gemma 거절 ----
                                # `deploy_env_runpod` 의 .env 본체에 base 변종 (`google/gemma-4-E4B`)
                                # 이 명시되면 Jenkinsfile default 가 덮어써져 chat_template 없는
                                # 이미지가 굽혀진다. 2026-05-19 의 prod 다운(QA #4) 의 root cause.
                                # 빌드 전에 끊어서 운영자가 즉시 .env 정정하도록 강제.
                                EFFECTIVE_REPO_ID="${HF_GEMMA_REPO_ID:-google/gemma-4-E4B-it}"
                                case "$EFFECTIVE_REPO_ID" in
                                    *-it|*-IT|*instruct*|*Instruct*|*INSTRUCT*)
                                        : ;;
                                    *)
                                        echo "[FATAL] HF_GEMMA_REPO_ID='$EFFECTIVE_REPO_ID' is not an instruct variant."
                                        echo "        base 모델은 tokenizer 에 chat_template 이 없어 vLLM 이"
                                        echo "        모든 chat completions 를 400 으로 거절합니다."
                                        echo "        Jenkins file credential 'deploy_env_runpod' 의 .env 본체"
                                        echo "        에서 HF_GEMMA_REPO_ID 라인을 삭제하거나 -it 변종으로 정정"
                                        echo "        한 뒤 재실행하세요. (예: google/gemma-4-E4B-it)"
                                        exit 1 ;;
                                esac

                                # ---- build + push (retry 3 회) ----
                                #
                                # HF_GEMMA_REPO_ID 기본값은 반드시 **instruct (-it)**.
                                # base 모델(`google/gemma-4-E4B`)은 tokenizer/모델 metadata 에
                                # chat_template 이 없어 transformers v4.44+ 에서 vLLM이
                                # OpenAI chat completions 호출을 400 으로 거절한다
                                # (`default chat template is no longer allowed`).
                                # llama.cpp 시대의 `HF_GEMMA_FILE`(단일 GGUF) 인자는
                                # vLLM 전환 후 사용되지 않으므로 제거.
                                # Track R: docker buildx + registry cache (mode=max) — Gemma
                                # safetensors (~8GB) HF download layer 가 다음 빌드에서 hit.
                                # `--push`: 8GB 이미지를 매 빌드 OCI 로 직렬화하던
                                # (`exporting to oci image format`) `--load` 경로 제거 — 가장
                                # 큰 시간 단축. 자세한 근거는 speech-worker stage 주석 참고.
                                echo "$DH_PASS" | docker login -u "$DH_USER" --password-stdin
                                n=0
                                until docker buildx build \
                                    --build-arg HF_TOKEN="$HF_TOKEN" \
                                    --build-arg HF_GEMMA_REPO_ID="$EFFECTIVE_REPO_ID" \
                                    --build-arg HF_REVISION="${HF_REVISION:-main}" \
                                    --cache-from=type=registry,ref=$IMAGE:buildcache \
                                    --cache-to=type=registry,ref=$IMAGE:buildcache,mode=max \
                                    --push \
                                    -t "$IMAGE_TAG" \
                                    -t "$IMAGE:latest" \
                                    -f BE/conversation-worker/Dockerfile \
                                    . ; do
                                    n=$((n + 1))
                                    [ "$n" -ge 3 ] && { echo "[conversation] buildx --push 3회 실패"; exit 1; }
                                    echo "[conversation] buildx --push attempt $n failed, retry in 5s"
                                    sleep 5
                                done
                                docker logout
                                rm -rf "$DOCKER_CONFIG"

                                # ---- rotate RunPod Pod via SDK ----
                                # POD_NAME=bareun-conversation-worker 로 export됐기 때문에
                                # 같은 deploy.py가 conversation Pod만 rotate. speech Pod은
                                # 다른 이름으로 살아있음.
                                cd Infra/runpod
                                python3 -m venv .venv
                                . .venv/bin/activate
                                pip install --quiet runpod
                                python deploy.py create \
                                    --image "$IMAGE_TAG" \
                                    --respect-hours
                            '''
                        }
                    }
                }
            }
        }
    }

    post {
        always {
            // 빌드/배포 완료 후 각 agent의 미사용 이미지 정리.
            // parallel stage가 모두 끝난 뒤 실행되므로 race 없음.
            // 실행 중인 컨테이너가 참조하는 이미지는 Docker가 자동 보호.
            node('ec2-agent') {
                sh 'docker image prune -af'
            }
            node('gcp-kafka-agent') {
                sh 'docker image prune -f'
            }
            node('gcp-monitoring-agent') {
                sh 'docker image prune -f'
            }
        }
        success {
            node('ec2-agent') {
                updateGitlabCommitStatus name: 'jenkins', state: 'success'
                echo '✅ 빌드 성공!'
            }
        }
        failure {
            node('ec2-agent') {
                updateGitlabCommitStatus name: 'jenkins', state: 'failed'
                echo '❌ 빌드 실패'
            }
        }
        aborted {
            node('ec2-agent') {
                updateGitlabCommitStatus name: 'jenkins', state: 'canceled'
            }
        }
    }
}