#include <stdio.h>
#include <stdlib.h>

int main( int argc, char *argv[] )
{
    int n, x, y;
    int c[2001];

    scanf( "%d %d %d", &n, &x, &y );

    for( int i=0; i<n; i++ ) c[i] = 0;

    for( int i=1; i<=n-1; i++ ) for( int j=i+1; j<=n; j++ ) {
        int t1 = j - i;
        int t2 = abs(x-i) + 1 + abs(y-j);
        int t = t1 < t2 ? t1 : t2;
        c[t] ++;
    }

    for( int i=1; i<n; i++ ) printf( "%d\n", c[i] );
}
