FROM opensourcecobol/opensourcecobol4j:20250307
SHELL ["/bin/bash", "-c"]

RUN dnf update -y \
 && dnf install -y \
      gcc gcc-c++ make autoconf automake libtool \
      bison flex gmp-devel libdb-devel libxml2-devel \
      ncurses-devel readline-devel wget tar xz unzip perl \
      bzip2 \
      python3 python3-pip python3-devel postgresql-devel \
      sqlite \
 && dnf clean all \
 && pip3 install --upgrade pip \
 && pip3 install psycopg2-binary openai picire

RUN mkdir -p /usr/src/gnucobol \
&& wget -qO /usr/src/gnucobol/gnucobol-3.2.tar.xz \
     https://ftp.gnu.org/gnu/gnucobol/gnucobol-3.2.tar.xz \
&& tar -xf /usr/src/gnucobol/gnucobol-3.2.tar.xz -C /usr/src/gnucobol \
&& cd /usr/src/gnucobol/gnucobol-3.2 \
&& ./configure --prefix=/usr/local \
&& make -j$(nproc) \
&& make install

RUN dnf install -y java-11-openjdk-devel gettext unzip \
 && wget -qO /usr/src/opensourcecobol4j.tar.gz \
      https://github.com/opensourcecobol/opensourcecobol4j/archive/refs/tags/v1.1.8.tar.gz \
 && mkdir -p /usr/src/gnucobol/cobj-src \
 && tar -xzf /usr/src/opensourcecobol4j.tar.gz -C /usr/src/gnucobol/cobj-src --strip-components=1 \
 && cd /usr/src/gnucobol/cobj-src \
 && ./configure --prefix=/usr/local --enable-utf8 \
 && touch cobj/*.m4 \
 && make -j$(nproc) \
 && make install \
 && ln -s /usr/local/lib/libcobj.jar /usr/local/libcobj.jar

ENV CLASSPATH="$CLASSPATH:/usr/local/lib/libcobj.jar"

RUN wget -qO /tmp/db-4.8.30.tar.gz \
      https://ftpmirror.your.org/pub/misc/Berkeley-DB/db-4.8.30.tar.gz \
 && mkdir -p /usr/src/db4.8 \
 && tar -xzf /tmp/db-4.8.30.tar.gz -C /usr/src/db4.8 --strip-components=1 \
 && cd /usr/src/db4.8/build_unix \
 && ../dist/configure --prefix=/usr/local/db4.8 --enable-compat185 --enable-posixmutexes \
 && make -j"$(nproc)" \
 && make install \
 && mkdir -p /usr/local/db4.8/include/db4 \
 && ln -sf ../db.h /usr/local/db4.8/include/db4/db.h \
 && ln -sf ../db_185.h /usr/local/db4.8/include/db4/db_185.h

COPY /translate/patch_vbisam.py /tmp/patch_vbisam.py

RUN wget -qO /tmp/vbisam-2.0.tar.bz2 \
      https://downloads.sourceforge.net/project/tiny-cobol/isam/vbisam-2.0.tar.bz2 \
 && mkdir -p /usr/src/vbisam \
 && tar -xjf /tmp/vbisam-2.0.tar.bz2 -C /usr/src/vbisam --strip-components=1 \
 && python3 /tmp/patch_vbisam.py /usr/src/vbisam \
 && cd /usr/src/vbisam \
 && CPPFLAGS="-I/usr/local/db4.8/include" CFLAGS="-std=gnu89" LDFLAGS="-L/usr/local/db4.8/lib" ./configure --prefix=/usr/local \
 && make -j"$(nproc)" \
 && make install

RUN wget -qO /tmp/tinycobol-0.66.tar.bz2 \
      https://downloads.sourceforge.net/project/tiny-cobol/tiny-cobol/0.66/tinycobol-0.66.tar.bz2 \
 && mkdir -p /usr/src/tinycobol \
 && tar -xjf /tmp/tinycobol-0.66.tar.bz2 -C /usr/src/tinycobol --strip-components=1 \
 && cd /usr/src/tinycobol \
 && CPPFLAGS="-I/usr/local/db4.8/include" CFLAGS="-std=gnu89 -fcommon" LDFLAGS="-L/usr/local/db4.8/lib" \
    ./configure --prefix=/usr/local --with-libdb=4 \
 && find . -name Makefile -print0 \
    | xargs -0 sed -i 's|^CCX=gcc$|CCX=gcc -std=gnu89 -fcommon -I/usr/local/db4.8/include|' \
 && make -j"$(nproc)" \
 && make install \
 && test -x /usr/local/bin/htcobol

ENV LD_LIBRARY_PATH=/usr/local/db4.8/lib:/usr/local/lib
ENV TCOB_OPTIONS_PATH=/usr/local/share/htcobol
ENV TCOB_RTCONFIG_PATH=/usr/local/share/htcobol

WORKDIR /translate
COPY /translate/transpile.py .
COPY /translate/llm_trans.py .
COPY /translate/api_templates.py .
COPY /translate/repair.py .
COPY /translate/llm_refac.py .
COPY /translate/gen_llm_test_cases.py .
COPY /translate/repair_configs.py .
COPY /translate/measure_coverage.py .
COPY /translate/measure_golden_coverage.py .
COPY /translate/base_trans_eval.py .
COPY /translate/rulebased_eval.py .

RUN mkdir -p /repaired/.cache
ENV TESTCACHE_DB=/repaired/.cache/testcache.sqlite
ENV POOL_SIZE=4
