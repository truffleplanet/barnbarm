pipeline {
    agent none

    stages {
        // MR 생성/업데이트 시 빌드 (CI)
        stage('CI - Build') {
            agent { label 'ec2-agent' }
            when {
                changeRequest()
            }
            steps {
                withCredentials([file(credentialsId: 'main_api_env', variable: 'ENV_FILE')]) {
                    sh '''
                        cd /home/ubuntu/jenkins/workspace/barnbarm_pipeline
                        rm -f Infra/main_api/.env
                        cp $ENV_FILE Infra/main_api/.env
                        cd Infra/main_api
                        docker compose build
                        rm -f .env
                    '''
                }
            }
        }

        // develop push/merge 시 배포 (CD)
        stage('CD - Deploy') {
            agent { label 'ec2-agent' }
            when {
                expression {
                    env.GIT_BRANCH == 'origin/develop'
                }
            }
            steps {
                withCredentials([
                    file(credentialsId: 'main_api_env', variable: 'ENV_FILE'),
                    string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                ]) {
                    sh '''
                        cd /home/ubuntu/deploy/S14P31A302
                        git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                        git pull origin develop
                        rm -f Infra/main_api/.env
                        cp $ENV_FILE Infra/main_api/.env
                        cd Infra/main_api
                        docker compose up -d --build
                        rm -f .env
                    '''
                }
            }
        }
    }

    post {
        success {
            echo '✅ 성공'
        }
        failure {
            echo '❌ 실패'
        }
    }
}