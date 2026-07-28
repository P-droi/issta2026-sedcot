FROM python:3.10-slim

ENV DEBIAN_FRONTEND=noninteractive \
    LD_LIBRARY_PATH=/usr/local/lib

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential autoconf automake libtool bison flex \
      wget xz-utils tar unzip bzip2 \
      libgmp-dev libdb-dev libxml2-dev libncurses-dev libreadline-dev \
      libpq-dev \
      python3 python3-pip python3-dev \
 && rm -rf /var/lib/apt/lists/*

RUN pip3 install --no-cache-dir --upgrade pip
RUN pip3 install --no-cache-dir psycopg2-binary psutil codebleu openai
RUN pip3 download --no-binary=:all: --no-deps tree-sitter==0.22.3 -d /tmp \
 && tar -xf /tmp/tree-sitter-0.22.3.tar.gz -C /tmp \
 && mkdir -p /usr/local/include/tree_sitter \
 && cp /tmp/tree-sitter-0.22.3/tree_sitter/core/lib/src/parser.h /usr/local/include/tree_sitter/parser.h \
 && rm -rf /tmp/tree-sitter-0.22.3 /tmp/tree-sitter-0.22.3.tar.gz
RUN pip3 install tree-sitter==0.22.3 tree-sitter-c==0.21.1

RUN mkdir -p /usr/src/gnucobol \
 && cd /usr/src/gnucobol \
 && wget -qO gnucobol.tar.xz https://ftp.gnu.org/gnu/gnucobol/gnucobol-3.2.tar.xz \
 && tar -xf gnucobol.tar.xz \
 && cd gnucobol-3.2 \
 && ./configure --prefix=/usr/local \
 && make -j"$(nproc)" \
 && make install \
 && cd / \
 && rm -rf /usr/src/gnucobol

RUN wget -qO /tmp/db-4.8.30.tar.gz \
      https://ftpmirror.your.org/pub/misc/Berkeley-DB/db-4.8.30.tar.gz \
 && mkdir -p /usr/src/db4.8 \
 && tar -xzf /tmp/db-4.8.30.tar.gz -C /usr/src/db4.8 --strip-components=1 \
 && cd /usr/src/db4.8/build_unix \
 && ../dist/configure --prefix=/usr/local/db4.8 --enable-compat185 --disable-mutexsupport \
 && make -j"$(nproc)" \
 && make install \
 && mkdir -p /usr/local/db4.8/include/db4 \
 && ln -sf ../db.h /usr/local/db4.8/include/db4/db.h \
 && ln -sf ../db_185.h /usr/local/db4.8/include/db4/db_185.h

COPY translations/translate/patch_vbisam.py /tmp/patch_vbisam.py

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
 && test -x /usr/local/bin/htcobol \
 && rm -rf /usr/src/tinycobol /usr/src/vbisam /usr/src/db4.8

ENV LD_LIBRARY_PATH=/usr/local/db4.8/lib:/usr/local/lib
ENV TCOB_OPTIONS_PATH=/usr/local/share/htcobol
ENV TCOB_RTCONFIG_PATH=/usr/local/share/htcobol

RUN mkdir -p /logs

COPY ablation/gen_golden_tests.py .
COPY ablation/run_golden_tests.py .
COPY ablation/gnucob_codebleu.py .
COPY ablation/run_llm_eval.py .
