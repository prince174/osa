#!/bin/sh
set -u
cat > /tmp/denial-settings.xml <<'EOF'
<settings>
  <mirrors><mirror><id>osa-denial-test</id><mirrorOf>*</mirrorOf>
    <url>http://osa-denial-nginx.osa.svc.cluster.local/repository/osa-cross-maven/</url>
  </mirror></mirrors>
</settings>
EOF
mvn --version
cat > /tmp/denial-project.xml <<'EOF'
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>example</groupId><artifactId>osa-denial-test</artifactId><version>1</version>
  <dependencies><dependency>
    <groupId>org.apache.logging.log4j</groupId><artifactId>log4j-core</artifactId><version>2.14.1</version>
  </dependency></dependencies>
</project>
EOF
mvn -B -U -s /tmp/denial-settings.xml -Dmaven.repo.local=/tmp/maven-denial-cache \
  -f /tmp/denial-project.xml compile \
  > /tmp/maven-denied.log 2>&1
status=$?
cat /tmp/maven-denied.log
printf '\nCLIENT_EXIT_CODE=%s\n' "$status"
test "$status" -ne 0
